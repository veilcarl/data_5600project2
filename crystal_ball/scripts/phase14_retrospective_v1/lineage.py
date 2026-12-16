"""Quantify rating drift and test the vintage normalization against the date scope."""
import subprocess

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from backups import ARCHIVE, rows, unpack
from common_retro import AUDIT, DATE, EVIDENCE, HIST, KEY, MACFAX, flag, js, output, sha, v3, verify_original, write_json
from scores import geom

VINTAGE="7bcbfd5"
NEUTRAL="1aa489c"

def git(*args):
    return subprocess.check_output(["git","--no-optional-locks",*args],cwd=MACFAX,text=True)

def check_normalization():
    records=[]
    for tag in ("nov19","nov21"):
        path=ARCHIVE[tag]
        scope={r["id"]:int(r["year"]) for r in rows(path,"core_season",("id","year"),
               lambda buf,pos:unpack(buf,pos,("year",))["year"] in set(map(str,HIST)))}
        actual_d1={y:set() for y in HIST}
        for r in rows(path,"core_teamseasonmembership",("season_id","team_id","is_d1"),
                     lambda buf,pos:unpack(buf,pos,("season_id",))["season_id"] in scope):
            if r["is_d1"]=="t":
                actual_d1[scope[r["season_id"]]].add(r["team_id"])
        dates={str(k):v for k,v in DATE.items()}
        def eligible(buf,pos):
            x=unpack(buf,pos,("season_year","game_date","status"))
            return (x["season_year"] in dates and x["game_date"] is not None
                    and x["game_date"]<=dates[x["season_year"]] and x["status"]=="final")
        upper={y:0 for y in HIST}
        pre_days={}
        for r in rows(path,"core_game",("id","season_year","home_team_id","away_team_id"),eligible):
            y=int(r["season_year"])
            upper[y]+=r["home_team_id"] in actual_d1[y] and r["away_team_id"] in actual_d1[y]
            pre_days[r["id"]]=y
        with_boxes={y:set() for y in HIST}
        for r in rows(path,"core_teamgamestats",("game_id","team_id","opponent_id"),
                      lambda buf,pos:unpack(buf,pos,("game_id",))["game_id"] in pre_days):
            y=pre_days[r["game_id"]]
            if r["team_id"] in actual_d1[y] and r["opponent_id"] in actual_d1[y]:
                with_boxes[y].add(r["game_id"])
        for r in rows(path,"core_nationalaverages",("season_id","total_games"),
             lambda buf,pos:unpack(buf,pos,("season_id",))["season_id"] in scope):
            y=scope[r["season_id"]]
            full=int(r["total_games"])
            records.append(dict(snapshot=tag,season=y,d1_teams=len(actual_d1[y]),normalizer_count=full,
                                upper_bound_final_d1_on_or_before_date=upper[y],
                                on_or_before_with_d1_box_side=len(with_boxes[y]),
                                minimum_postcutoff_game_count=full-len(with_boxes[y])))
    check=pd.DataFrame(records).sort_values(["snapshot","season"])
    assert len(check)==10
    return check

def flags(group):
    f,t,a,b,c,d,_=geom.boundary(group)
    p,e=group.adj_tempo,group.adj_em
    floor=np.where(p<=b,t+(f-t)*(p-a)/(b-a),np.where(p<c,f,f+(t-f)*(p-c)/(d-c)))
    return p.between(a,d)&e.ge(floor)&e.le(t)

def summary(table,latest):
    base=table[table.season.isin(HIST)].copy()
    live=latest[KEY+["adj_em","adj_tempo","computed_at","is_reclassifying"]]
    compared=base.merge(live,on=KEY,how="left",validate="one_to_one",suffixes=("_old","_current"))
    out=[]
    entrants=[]
    archived=pd.read_csv(EVIDENCE/"archived_pregame_ratings.csv",dtype={"team_id":str})
    db=base.merge(archived,on=KEY,how="inner",validate="one_to_many",suffixes=("_old","_backup"))
    archive_rows=[]
    for (snap,y),d in db.groupby(["snapshot","season"]):
        all_keys=base.season.eq(y).sum()
        n=d.adj_em_backup.notna().sum()
        e=d.adj_em_backup-d.adj_em_old
        rate=e.abs()
        archive_rows.append(dict(snapshot=snap,season=y,original_team_count=all_keys,paired_teams=n,
                                 changed_adjem=int(rate.gt(1e-8).sum()),mean_abs_adj_em=rate.mean(),
                                 median_abs_adj_em=rate.median(),max_abs_adj_em=rate.max(),
                                 first_computed_at=d.computed_at.min(),last_computed_at=d.computed_at.max()))
    for y,part in compared.groupby("season"):
        orig=part[~flag(part.is_reclassifying_old)].set_index("team_id")
        current=part[~flag(part.is_reclassifying_current)&part.adj_em_current.notna()].set_index("team_id")
        a=flags(orig.rename(columns={"adj_em_old":"adj_em","adj_tempo_old":"adj_tempo"}))
        b=flags(current.rename(columns={"adj_em_current":"adj_em","adj_tempo_current":"adj_tempo"}))
        part=part.assign(trapezoid_original=part.team_id.map(a),trapezoid_current=part.team_id.map(b))
        for layer,using in (("entrants",part[flag(part.made_tournament)]),("all_v3_d1",part),
                             ("matching_non_reclassifying",part[part.team_id.isin(a.index.intersection(b.index))])):
            d=using.dropna(subset=["adj_em_old","adj_em_current"])
            z=(d.adj_em_current-d.adj_em_old).abs()
            pair=d.dropna(subset=["trapezoid_original","trapezoid_current"])
            changed=~pair.trapezoid_original.eq(pair.trapezoid_current)
            out.append(dict(season=y,scope=layer,compared=len(d),changed=int(z.gt(1e-8).sum()),
                mean_abs=z.mean(),median_abs=z.median(),max_abs=z.max(),
                spearman_rank=float(spearmanr(d.adj_em_old,d.adj_em_current).statistic),
                trapezoid_comparable=len(pair),trapezoid_changed=int(changed.sum()),
                trapezoid_gained=int((changed&pair.trapezoid_current.eq(True)).sum()),
                trapezoid_lost=int((changed&pair.trapezoid_original.eq(True)).sum()),
                original_trapezoid_population=len(a),live_trapezoid_population=len(b)))
            if layer=="entrants":
                entrants.extend(dict(season=y,team_id=r.team_id,absolute_adj_em_delta=abs(r.adj_em_current-r.adj_em_old),
                                    trapezoid_gained=bool(r.trapezoid_current) and not bool(r.trapezoid_original),
                                    trapezoid_lost=bool(r.trapezoid_original) and not bool(r.trapezoid_current))
                                for r in pair.itertuples())
    return pd.DataFrame(out),pd.DataFrame(entrants),pd.DataFrame(archive_rows)

def main():
    verify_original()
    full,diffs,archives=summary(v3(),pd.read_csv(EVIDENCE/"current_ratings.csv",dtype={"team_id":str}))
    output(EVIDENCE/"adj_em_and_trapezoid_drift.csv",full)
    output(EVIDENCE/"entrant_rating_drift.csv",diffs)
    output(EVIDENCE/"v3_archive_matches.csv",archives)
    proof=check_normalization()
    output(EVIDENCE/"normalizer_cutoff_counts.csv",proof)
    archive_check=archives[archives.snapshot.isin(("nov19","nov21"))]
    assert archive_check.changed_adjem.eq(0).all() and archive_check.paired_teams.eq(archive_check.original_team_count).all()
    cmd="backend/data_fixes/2026-11-13_task6d_recompute_all.py"
    run=git("show",f"{VINTAGE}:{cmd}")
    assert "post-tournament chain, then the pre-tournament chain" in run
    assert '"compute_national_averages"' in run.split("PRE =")[0]
    assert '"compute_national_averages"' not in run.split("PRE =")[1].split("WARN_RE")[0]
    for path in ("compute_adjusted_ratings","compute_adjusted_four_factors"):
        src=git("show",f"{VINTAGE}:backend/ncaa/management/commands/{path}.py")
        assert "NationalAverages.objects.get(season=season)" in src
    neutral=git("show","-s","--format=%B",NEUTRAL)
    assert "589 games" in neutral and "Pre: 0.142 / 0.749" in neutral
    all_confirmed=proof.groupby("season").minimum_postcutoff_game_count.min()
    source_state=dict(archived_v3_adj_em_exact_match_seasons=list(HIST),v3_build_revision=VINTAGE,
                      neutral_site_revision=NEUTRAL,schedule_followup_revision="6f56386",
                      archive_record_sha256=sha(EVIDENCE/"archive_manifest.json"),
                      confirmed_postcutoff_normalizer=bool(all_confirmed.gt(0).all()),
                      minimum_postcutoff_game_count={str(y):int(n) for y,n in all_confirmed.items()},
                      note="The full-season normalizer sees later games. The archive test uses only the stored aggregate count and an upper bound that exactly reproduces the archived distinct-game filter through the stored Selection Sunday date, including same-date finals and possible zero scores. It does not decode later-game scores or team identity fields.",
                      confirmed_dependencies=["adj_em","adj_drb_pct","adj_orb_pct","adj_opp_tov_pct","inside_trapezoid","raw_under10","game_recent10_change"],
                      additional_risk="WAB uses stored efficiency and shared national/HCA inputs. Archived SOS needs its own provenance approval. Neither is substituted.",
                      attribution="2026 drift from Nov 24 neutral flag correction, with matching cited national 0.142 mean and 0.749 maximum. SOS has a separate cancellation treatment change. Neither alone implies new tournament games entered the direct game scope.")
    write_json(EVIDENCE/"rating_lineage.json",source_state)

if __name__=="__main__":
    main()
