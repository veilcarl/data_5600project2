"""Outcome-free player and ranking sensitivities under prespecified assumptions."""
from collections import defaultdict
from datetime import date
import sys

import numpy as np
import pandas as pd

from settings import CB, KAGGLE, KEY, OUT, RAW, RELEASE, YEARS, load, output, read

EXPANSION = CB/"scripts/phase5_expansion_v1"
sys.path.insert(0,str(EXPANSION))


def players():
    p = load(EXPANSION/"player_quality.py", "phase5f_player_math")
    # The release helper writes quarantine tables. Its read-only math is reused here
    # with publication suppressed. It has no database or network calls.
    p.csv = lambda path, frame: None
    frames = p.scope_frames()
    release = read(RELEASE/"player/team_player_quality_features.csv").set_index(KEY)
    rows = []
    for y in YEARS:
        cov, group, bench, _, _ = p.build_season(y,frames[y])
        for t in cov.itertuples(index=False):
            tid = int(t.team_id)
            q = group[group.team_id.eq(t.team_id)]
            result = {"season":y,"team_id":tid}
            primary = p.quality_row(q)
            for threshold in (80,90,95):
                ok = p.gate(t.general_game_cov,t.general_minute_cov,threshold/100)
                bok = p.gate(t.starter_game_cov,t.starter_minute_cov,threshold/100) and t.team_id in bench.index
                for metric, key in (("rotation","rotation_weighted_pq200"),("star","best_pq200"),("cast","cast_weighted_pq200")):
                    result[f"pq_{metric}_g{threshold}"] = primary[key] if ok else None
                result[f"bench_g{threshold}"] = (40*bench.loc[t.team_id,"num"]/bench.loc[t.team_id,"minutes"]) if bok else None
            for strength in (100,400):
                adjusted = q.assign(pq200=q[f"pq{strength}"],
                    above_baseline_value=p.above_quality(q[f"pq{strength}"],release.loc[(y,tid),"national_pq1"],q.minutes))
                alt = p.quality_row(adjusted)
                for label,key in (("rotation","rotation_weighted_pq200"),("star","best_pq200"),("cast","cast_weighted_pq200")):
                    result[f"pq_{label}_{strength}"] = alt[key] if result["pq_rotation_g90"] is not None else None
            rows.append(result)
        print("player sensitivity",y,flush=True)
    out = pd.DataFrame(rows)
    for a,b in (("pq_rotation_g90","rotation_weighted_pq200"),("pq_star_g90","best_pq200"),
                ("pq_cast_g90","cast_weighted_pq200"),("bench_g90","true_nonstarter_pq1_per40")):
        u = out.set_index(KEY)[a].reindex(release.index)
        np.testing.assert_allclose(u,release[b],rtol=1e-7,atol=1e-7,equal_nan=True)
    output(RAW/"player_sensitivity.csv",out.drop(columns=[c for c in out if c.endswith("_g90")]))


def massey():
    m = load(EXPANSION/"massey_ordinals.py","phase5f_massey_math")
    fixed = {"COL","DOL","MOR","POM","SAG","WLK"}
    dates = {int(r.season):date.fromisoformat(r.selection_date) for r in read(RELEASE/"cutoff/eligibility.csv",
                 ["season","selection_date"]).drop_duplicates().itertuples()}
    meta = m.metadata()
    active = defaultdict(set)
    for r in m.source_rows("MTeamConferences"):
        active[int(r["Season"])].add(r["TeamID"])
    linked = defaultdict(dict)
    for (y,tid),mid in m.crosswalk().items():
        linked[y][tid]=mid
    m.RELEASE_GUARD_DAYS=7
    rows = []
    cohort_coverage=[]
    prior_roster = None
    four = read(KAGGLE/"massey/system_snapshot_coverage.csv")
    for y,raw in m.date_groups():
        if y not in YEARS:
            continue
        day = (dates[y]-m.day0(meta[y])).days
        cov,data = m.review_year(y,raw,active[y],linked[y],day)
        elig = {r["system"] for r in cov if r["passes_available_panel"]}
        assert all(r["snapshot_day"]<=day-7 for r in data)
        seven = defaultdict(list)
        for r in data:
            seven[r["team_id"]].append(r)
        previous = defaultdict(list)
        for r in m.read_csv(KAGGLE/f"massey/systems/{y}.csv"):
            r["ordinal_rank"]=int(r["ordinal_rank"])
            r["snapshot_day"]=int(r["snapshot_day"])
            for f in ("early_rank_improvement","recent_rank_improvement_per_week","season_rank_sd"):
                r[f]=float(r[f]) if r[f] else None
            previous[r["team_id"]].append(r)
        known = set(four.loc[four.season.eq(y)&four.passes_available_panel,"system"])
        historical = (prior_roster & known) if prior_roster is not None else set()
        for tid in linked[y].values():
            b=m.aggregate(seven[tid],fixed)
            a=m.aggregate(seven[tid],elig)
            x=m.aggregate(previous[tid],historical)
            rows.append(dict(season=y,team_id=int(tid),massey_bal7_median=b["consensus_median"],
                massey_bal7_iqr=b["consensus_iqr"],massey_av7_median=a["consensus_median"],
                massey_bal7_observed_systems=b["observed_systems"],massey_av7_observed_systems=a["observed_systems"],
                massey_prior_panel_median=x["consensus_median"],massey_prior_panel_systems=x["observed_systems"]))
        cohort_coverage.append(dict(season=y,fixed_codes=len(fixed),fixed_seven_guard_available=len(fixed&elig),
              all_seven_guard_available=len(elig),prior_only_selected_codes=len(historical),
              prior_only_codes="|".join(sorted(historical))))
        prior_roster = known if prior_roster is None else prior_roster & known
    output(RAW/"massey_sensitivity.csv",pd.DataFrame(rows))
    output(OUT/"massey_assumptions.csv",pd.DataFrame(cohort_coverage))


if __name__ == "__main__":
    players()
    massey()
