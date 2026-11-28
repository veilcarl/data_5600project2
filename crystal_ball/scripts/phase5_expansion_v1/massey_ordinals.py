"""Audit dated ordinal systems and construct quality-selected consensus candidates."""
import csv as csv_io
from collections import Counter, defaultdict
from datetime import date
from itertools import groupby
from statistics import mean, median, pstdev

import pandas as pd

from paths import DEVELOPMENT, RAW, RESULTS, V3, read_csv, write_csv, write_json
from kaggle_core import DEST, PAGE, crosswalk, day0, metadata, source_file, source_rows
from scoring_features import csv

EARLY_DAY=65
EARLY_LOOKBACK=21
LOOKBACK=21
RELEASE_GUARD_DAYS=4
MIN_COMPLETE=.95
MIN_ROSTERED_SYSTEMS=3
RECENT_WINDOW=35
DELI="https://www.kaggle.com/competitions/march-machine-learning-mania-2026/discussion/680419"
HIST_DOC="https://www.kaggle.com/competitions/march-machine-learning-mania-2023/data"


def q(vec,p):
    values=sorted(vec)
    i=p*(len(values)-1)
    lo=int(i)
    return values[lo]+(i-lo)*(values[min(lo+1,len(values)-1)]-values[lo])


def date_groups():
    with source_file("MMasseyOrdinals").open(newline="",encoding="utf-8-sig") as file:
        reader=csv_io.reader(file)
        assert next(reader)==["Season","RankingDayNum","SystemName","TeamID","OrdinalRank"]
        previous=0
        for year,rows in groupby(reader,key=lambda x:int(x[0])):
            if year<previous:
                raise ValueError("Massey table is not grouped in chronological season order")
            if year>2021:
                break
            yield year,rows
            previous=year


def source_snapshots(rows,active):
    local=defaultdict(dict)
    duplicates=Counter()
    invalid=Counter()
    records=Counter()
    for year,day,system,kid,rank in rows:
        d=int(day)
        key=system,d
        records[system]+=1
        ranks=local[key]
        if kid in ranks:
            duplicates[key]+=1
        n=int(rank) if rank.isdigit() else 0
        if kid not in active or not 1<=n<=len(active):
            invalid[key]+=1
        ranks[kid]=n
    return local,duplicates,invalid,records


def review_year(year,rows,active,linked,forecast_day):
    snap,duplicates,invalid,records=source_snapshots(rows,active)
    linked_ids=set(linked)
    by_system=defaultdict(list)
    for system,day in sorted(snap):
        by_system[system].append(day)
    ranking_rows, coverage = [],[]
    for system,days in by_system.items():
        def complete(d):
            key=system,d
            has=set(snap[key])
            return (not duplicates[key] and not invalid[key] and len(has & active)/len(active)>=MIN_COMPLETE
                    and len(has & linked_ids)/len(linked_ids)>=MIN_COMPLETE)
        limit=forecast_day-RELEASE_GUARD_DAYS
        eligible=[d for d in days if complete(d) and d<=limit]
        recent=[d for d in eligible if d>=limit-LOOKBACK]
        chosen=max(recent) if recent else None
        early=max((d for d in eligible if EARLY_DAY-EARLY_LOOKBACK<=d<=EARLY_DAY),default=None)
        coverage.append(dict(season=year,system=system,rows=records[system],snapshots=len(days),first_day=min(days),
                last_day=max(days),strictly_preselection_snapshots=sum(d<forecast_day for d in days),
                selection_or_later_snapshots=sum(d>=forecast_day for d in days),
                latest_guarded_complete_day=chosen,early_complete_day=early,
                selected_fraction=len(snap[system,chosen])/len(active) if chosen is not None else None,
                duplicate_key_rows=sum(duplicates[system,d] for d in days),
                invalid_or_outside_d1_rows=sum(invalid[system,d] for d in days),
                passes_available_panel=(chosen is not None)))
        if chosen is None or year not in DEVELOPMENT:
            continue
        trajectory=[d for d in eligible if chosen-RECENT_WINDOW<=d<=chosen]
        stability=[d for d in eligible if EARLY_DAY-EARLY_LOOKBACK<=d<=chosen]
        for kid,rank in snap[system,chosen].items():
            tid=linked.get(kid)
            if not tid:
                continue
            history=[(d,snap[system,d][kid]) for d in trajectory if kid in snap[system,d]]
            season_path=[snap[system,d][kid] for d in stability if kid in snap[system,d]]
            early_rank=snap[system,early].get(kid) if early is not None else None
            initial=history[0] if history else None
            rate=7*(initial[1]-rank)/(chosen-initial[0]) if initial and chosen-initial[0]>=7 else None
            ranking_rows.append(dict(season=year,team_id=tid,system=system,snapshot_day=chosen,ordinal_rank=rank,
                early_rank=early_rank,early_rank_improvement=early_rank-rank if early_rank is not None else None,
                recent_rank_improvement_per_week=rate,season_rank_sd=pstdev(season_path) if len(season_path)>=3 else None))
    return coverage,ranking_rows


def aggregate(group,systems):
    seen=[r for r in group if r["system"] in systems]
    n=len(seen)
    rank=[r["ordinal_rank"] for r in seen]
    suitable=n>=MIN_ROSTERED_SYSTEMS
    row=dict(expected_systems=len(systems),observed_systems=n,team_system_coverage=n/len(systems) if systems else None,
        oldest_snapshot_day=min((r["snapshot_day"] for r in seen),default=None),
        latest_snapshot_day=max((r["snapshot_day"] for r in seen),default=None))
    rank_stats={"median":median,"mean":mean,"sd":pstdev,"iqr":lambda x:q(x,.75)-q(x,.25),"best":min,"worst":max}
    row.update({f"consensus_{name}":reducer(rank) if suitable else None for name,reducer in rank_stats.items()})
    row.update({f"top_{k}_share":sum(i<=k for i in rank)/n if suitable else None for k in (5,10,25)})
    for col in ("early_rank_improvement","recent_rank_improvement_per_week","season_rank_sd"):
        values=[r[col] for r in seen if r[col] is not None]
        row[col+"_systems"]=len(values)
        row[col+"_median"]=median(values) if len(values)>=MIN_ROSTERED_SYSTEMS else None
    return row


def main():
    dates={int(r["season"]):date.fromisoformat(r["selection_date"]) for r in read_csv(RAW/"cutoff/eligibility.csv")}
    meta=metadata()
    active=defaultdict(set)
    for r in source_rows("MTeamConferences",range(2003,2022)):
        active[int(r["Season"])].add(r["TeamID"])
    ids=defaultdict(dict)
    for (y,k),tid in crosswalk().items():
        ids[y][k]=tid
    snapshot_rows, all_coverage = defaultdict(list),[]
    for y,rows in date_groups():
        day=(dates[y]-day0(meta[y])).days if y in DEVELOPMENT else 132
        identity=ids[y] if y in DEVELOPMENT else {k:k for k in active[y]}
        coverage, ranked=review_year(y,rows,active[y],identity,day)
        all_coverage.extend(coverage)
        if y in DEVELOPMENT:
            print(y,len(coverage),sum(r["passes_available_panel"] for r in coverage),len(ranked),flush=True)
            snapshot_rows[y]=ranked
    annual=defaultdict(set)
    for r in all_coverage:
        if r["season"] in DEVELOPMENT and r["passes_available_panel"]:
            annual[r["season"]].add(r["system"])
    balanced=set.intersection(*(annual[y] for y in DEVELOPMENT))
    all_systems=defaultdict(list)
    for r in all_coverage:
        all_systems[r["system"]].append(r)
        r["balanced_panel"]=r["system"] in balanced
    continuity=[]
    for code,s in sorted(all_systems.items()):
        seen=sorted(r["season"] for r in s)
        usable=[r["season"] for r in s if r["passes_available_panel"] and r["season"] in DEVELOPMENT]
        continuity.append(dict(system=code,first_observed_year=seen[0],last_observed_year=seen[-1],
                observed_years="|".join(map(str,seen)),eligible_development_years="|".join(map(str,usable)),
                eligible_development_seasons=len(usable),in_balanced_panel=code in balanced))
    rows=[]
    brackets=pd.read_csv(DEST/"bracket_teams.csv",dtype={"team_id":str})
    brackets["expected_seed_midpoint"]=brackets.groupby("season")["seed"].rank(method="average")
    legacy=pd.read_csv(V3,usecols=["season","team_id","rank_adj_em"],dtype={"team_id":str})
    strict=pd.read_csv(RAW/"ratings/strict_rating_prototype.csv",usecols=["season","team_id","adj_em"],dtype={"team_id":str})
    strict["strict_research_adjem_rank"]=strict.groupby("season").adj_em.rank(ascending=False,method="min")
    for y in DEVELOPMENT:
        seed=snapshot_rows[y]
        if seed:
            write_csv(DEST/f"massey/systems/{y}.csv",seed)
        by_team=defaultdict(list)
        for r in seed:
            by_team[r["team_id"]].append(r)
        for kid,tid in ids[y].items():
            lane=by_team[tid]
            for panel,systems in (("balanced",balanced),("available",annual[y])):
                rows.append(dict(season=y,team_id=tid,panel=panel,**aggregate(lane,systems)))
    feat=pd.DataFrame(rows)
    feat=feat.merge(brackets[["season","team_id","expected_seed_midpoint"]],on=["season","team_id"],
                    how="left",validate="many_to_one").merge(legacy,on=["season","team_id"],how="left",validate="many_to_one").merge(
                    strict[["season","team_id","strict_research_adjem_rank"]],on=["season","team_id"],validate="many_to_one")
    seeded=feat.expected_seed_midpoint.notna()
    feat["consensus_rank_within_announced_field"]=feat.loc[seeded].groupby(
        ["season","panel"]).consensus_median.rank(method="average")
    feat["consensus_field_rank_minus_seed_midpoint"]=feat.consensus_rank_within_announced_field-feat.expected_seed_midpoint
    feat["consensus_median_minus_legacy_adjem_rank"]=feat.consensus_median-feat.rank_adj_em
    feat["consensus_median_minus_strict_research_adjem_rank"]=feat.consensus_median-feat.strict_research_adjem_rank
    csv(DEST/"massey/consensus_features.csv",feat)
    write_csv(DEST/"massey/system_snapshot_coverage.csv",all_coverage)
    write_csv(DEST/"massey/system_continuity.csv",continuity)
    csv(RESULTS/"kaggle_massey_panel_coverage.csv",feat.groupby(["season","panel"],as_index=False).agg(
        systems=("expected_systems","max"),team_seasons=("team_id","count"),
        with_consensus=("consensus_median","count"),mean_observed_system_share=("team_system_coverage","mean"),
        with_early_change=("early_rank_improvement_median","count"),with_recent_change=("recent_rank_improvement_per_week_median","count"),
        with_stability=("season_rank_sd_median","count")))
    write_json(RESULTS/"kaggle_massey_manifest.json",dict(systems_through_2021=len(continuity),balanced_systems=sorted(balanced),
        raw_audit_years=sorted({r["season"] for r in all_coverage}),range="Development only for candidate predictors.",
        window_days=LOOKBACK,release_guard_days=RELEASE_GUARD_DAYS,min_complete=MIN_COMPLETE,min_systems=MIN_ROSTERED_SYSTEMS,
        panel="Balanced intersection of season-eligible systems. Available panel retains per-season counts and fixed gates.",
        timing="Kaggle date convention, not timestamp proof for individual publishers. DayNum 132 and 133 excluded.",
        continuity="System codes are consistent identifiers subject to undocumented provider methodology changes.",
        main_source=PAGE,publisher_notice=DELI,historical_documentation=HIST_DOC))


if __name__=="__main__":
    main()
