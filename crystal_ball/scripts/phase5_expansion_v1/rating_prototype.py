"""Rebuild legacy-date and strict snapshots in memory and quantify parity."""
import importlib.util
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from paths import DEVELOPMENT, GAMES, RAW, RESULTS, V3, digest, is_true, write_csv, write_json
from scoring_features import csv
from team_boxes import DEST as TEAM_BOXES

MACFAX=Path("/home/spencer/Workspace/macfax/backend")
REPLAY=MACFAX/"backtesting/rating_replay.py"
DEST=RAW/"ratings"
FACTOR_NAMES=("adj_efg_pct","adj_tov_pct","adj_orb_pct","adj_ftr",
              "adj_opp_efg_pct","adj_opp_tov_pct","adj_opp_orb_pct","adj_drb_pct","adj_opp_ftr")
LEGACY_FIELDS=("adj_o","adj_d","adj_em","adj_tempo","adj_efg_pct","adj_opp_efg_pct","adj_tov_pct",
               "adj_opp_tov_pct","adj_orb_pct","adj_drb_pct","adj_ftr","adj_opp_ftr","ffi_adj","sos_rank","wab","d1_games")


def load_ratings():
    spec=importlib.util.spec_from_file_location("macfax_readonly_rating_replay",REPLAY)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=mod
    spec.loader.exec_module(mod)
    return mod


def game_factors(stats):
    cols=["team_id","opponent_id","game_id","pts","fgm","fga","fg3m","fta","oreb","dreb","tov"]
    box=stats[cols]
    opp=box.rename(columns={c:"opp_"+c for c in cols if c not in {"game_id","team_id","opponent_id"}})
    opp=opp.rename(columns={"team_id":"opponent_id","opponent_id":"team_id"})
    paired=stats.merge(opp,on=["game_id","team_id","opponent_id"],validate="one_to_one")
    paired["poss_team"]=paired.fga-paired.oreb+paired.tov+.44*paired.fta
    paired["poss_opp"]=paired.opp_fga-paired.opp_oreb+paired.opp_tov+.44*paired.opp_fta
    paired["poss_game"]=(paired.poss_team+paired.poss_opp)/2
    paired=paired[(paired.fga>0)&(paired.opp_fga>0)&(paired.poss_team>0)&(paired.poss_opp>0)].copy()
    return paired


def fallback_minutes(row):
    if pd.notna(row.minutes) and 40<=row.minutes<=120:
        return int(row.minutes)
    if row.period_count>=2:
        return 40+5*(int(row.period_count)-2)
    return 45 if is_true(row.went_to_ot) else 40


def national(p):
    poss=p.poss_game.sum()
    return SimpleNamespace(avg_ortg=100*p.pts.sum()/poss,avg_pace=40*poss/p.game_minutes.sum(),
        avg_efg=100*(p.fgm.sum()+.5*p.fg3m.sum())/p.fga.sum(),avg_tov=100*p.tov.sum()/poss,
        avg_orb=100*p.oreb.sum()/(p.oreb.sum()+p.opp_dreb.sum()),avg_ftr=100*p.fta.sum()/p.fga.sum())


def factors(p, nat, k, n):
    ti,oi=p.team_index.to_numpy(),p.opp_index.to_numpy()
    def pct(num,den):
        return (100*num/den.where(den>0)).round(1)
    oe=pct(p.fgm+.5*p.fg3m,p.fga)
    de=pct(p.opp_fgm+.5*p.opp_fg3m,p.opp_fga)
    ot=pct(p.tov,p.poss_team)
    dt=pct(p.opp_tov,p.poss_opp)
    obr=pct(p.oreb,p.oreb+p.opp_dreb)
    dbr=pct(p.opp_oreb,p.opp_oreb+p.dreb)
    of=pct(p.fta,p.fga)
    df=pct(p.opp_fta,p.opp_fga)
    raw=np.column_stack((oe,ot,obr,of,de,dt,dbr,100-dbr,df))
    priors=np.array([nat.avg_efg,nat.avg_tov,nat.avg_orb,nat.avg_ftr,nat.avg_efg,nat.avg_tov,
                     nat.avg_orb,100-nat.avg_orb,nat.avg_ftr])
    anchors=priors.copy()
    anchors[7]=nat.avg_orb  # MacFax adjusts DRB against the opponent's offensive rebounding.
    opposites=[4,5,6,8,0,1,2,2,3]
    weight=p.poss_game.to_numpy()
    denominator=np.bincount(ti,weights=weight,minlength=n)+k
    site=np.column_stack([p.site_factor]*4+[p.defensive_site_factor]*5)
    adjusted=np.tile(priors,(n,1))
    absolute=raw*weight[:,None]*site*anchors
    for _ in range(75):
        divisor=adjusted[oi][:,opposites]
        step=np.divide(absolute,divisor,out=np.zeros_like(absolute),
                       where=(~np.isnan(absolute))&(divisor>0))
        updated=(np.column_stack([np.bincount(ti,weights=step[:,i],minlength=n) for i in range(len(priors))])
                 +k*priors)/denominator[:,None]
        delta=np.max(np.abs(adjusted-updated))
        adjusted=updated
        if delta<.01:
            break
    return adjusted


def season_ratings(rows, box, ref_date, mod):
    ids=sorted(set(rows.team_id))
    ix={v:i for i,v in enumerate(ids)}
    stats=box[box.game_id.isin(rows.game_id)].copy()
    lookup=rows[["game_id","team_id","opp_id","game_date","pts","is_home","neutral_site"]].copy()
    stats=stats.merge(lookup,on=["game_id","team_id"],suffixes=("","_observed"),validate="one_to_one")
    keys=stats.opponent_id.eq(stats.opp_id)&stats.game_date.eq(stats.game_date_observed)&stats.pts.eq(stats.pts_observed)
    stats=stats[keys]
    paired=game_factors(stats)
    paired["site"]=np.where(paired.neutral_site.map(is_true),"neutral",
                            np.where(paired.is_home.map(is_true),"home","away"))
    paired["site_factor"]=paired.site.map({"home":.9862,"away":1.0140,"neutral":1.0})
    paired["defensive_site_factor"]=paired.site.map({"home":1.0140,"away":.9862,"neutral":1.0})
    paired["game_minutes"]=[fallback_minutes(r) for r in paired.itertuples()]
    paired["team_index"]=paired.team_id.map(ix)
    paired["opp_index"]=paired.opponent_id.map(ix)
    nat=national(paired)
    data_fields=["game_id","team_id","opponent_id","pts","poss_team","game_minutes","site_factor","defensive_site_factor"]
    games=[SimpleNamespace(**r) for r in paired[data_fields].to_dict("records")]
    by_team=defaultdict(list)
    for g in games:
        by_team[g.team_id].append(g)
    dates={r.game_id:date.fromisoformat(r.game_date) for r in paired.itertuples()}
    gtw,tts=mod.time_weights(games,dates,ref_date)
    k=max(150,min(300,300-6.25*len(stats)/len(ids)))
    freeze=int(max(4,min(20,len(stats)/len(ids)/2)))
    rating=mod.run_ratings(by_team,games,{(g.game_id,g.team_id):g for g in games},ids,nat,gtw,tts,k,
                           freeze_iteration=freeze)
    ff=factors(paired,nat,max(150,min(300,300-6.25*len(paired)/len(ids))),len(ids))
    data=pd.DataFrame([dict(team_id=t,adj_o=rating[t]["aor"],adj_d=rating[t]["adr"],adj_tempo=rating[t]["pace"])
                       for t in ids])
    data["adj_em"]=data.adj_o-data.adj_d
    for i,col in enumerate(FACTOR_NAMES):
        data[col]=ff[:,i]
    edge=pd.DataFrame({"efg":data.adj_efg_pct-data.adj_opp_efg_pct,"tov":data.adj_opp_tov_pct-data.adj_tov_pct,
                       "reb":data.adj_orb_pct-data.adj_opp_orb_pct,"ftr":data.adj_ftr-data.adj_opp_ftr}).round(2)
    z=(edge-edge.mean())/edge.std(ddof=0).replace(0,np.nan)
    z=z.fillna(0)
    data["ffi_adj"]=(50+20*(z@[.47,.24,.21,.08])).clip(0,100).round(1)
    data=data.set_index("team_id")
    bubble=data.sort_values("adj_em",ascending=False).iloc[44].name
    schedule=rows[["team_id","opp_id","neutral_site","is_home","pts","opp_pts"]].copy()
    schedule["d1_wins"]=(schedule.pts>schedule.opp_pts).astype(int)
    schedule["shift"]=np.where(schedule.neutral_site.map(is_true),0,
                               np.where(schedule.is_home.map(is_true),1,-1))
    schedule["sos_p"]=1/(1+np.exp((schedule.opp_id.map(data.adj_em)-1.5*schedule["shift"])/10))
    probabilities=[]
    for row in schedule.itertuples(index=False,name=None):
        team,opp,neutral,home,pts,opp_pts,won,shift,sos=row
        margin=mod.predict_margin(rating[bubble],rating[opp],nat,bool(shift==0),hca=0)+1.85*shift
        probabilities.append(.5*(1+math.erf(margin/(11.08*math.sqrt(2)))))
    schedule["wab_value"]=schedule.d1_wins-probabilities
    schedule_stats=schedule.groupby("team_id").agg(sos_win_pct=("sos_p","mean"),wab=("wab_value","sum"),
        d1_games=("opp_id","size"),d1_wins=("d1_wins","sum"),d1_points_per_game=("pts","mean"),
        d1_points_allowed_per_game=("opp_pts","mean"))
    data=data.join(schedule_stats)
    data["sos_rank"]=data.sos_win_pct.rank(method="min",ascending=True)
    data["paired_box_sides"]=paired.groupby("team_id").size()
    data["paired_box_sides"]=data.paired_box_sides.fillna(0)
    data["paired_box_coverage"]=data.paired_box_sides/data.d1_games
    data["rating_input_status"]=np.where(data.paired_box_coverage>=.90,"paired_boxes_at_least_90pct","low_paired_box_coverage")
    return data.reset_index(),dict(ortg=nat.avg_ortg,pace=nat.avg_pace,paired_sides=len(paired),
                                  ft_prior=nat.avg_ftr,shrinkage_k=k,freeze_iteration=freeze)


def compare(y, replay, legacy, strict):
    out=[]
    a=legacy.merge(replay,on="team_id",suffixes=("_v3","_replay"),validate="one_to_one").merge(
        strict,on="team_id",validate="one_to_one")
    for field in LEGACY_FIELDS:
        valid=a[f"{field}_v3"].notna()&a[f"{field}_replay"].notna()
        delta=(a.loc[valid,f"{field}_replay"]-a.loc[valid,f"{field}_v3"]).abs()
        strict_delta=a[field]-a[f"{field}_replay"]
        corr=None if a.loc[valid,f"{field}_v3"].nunique()<2 or a.loc[valid,f"{field}_replay"].nunique()<2 else (
            a.loc[valid,f"{field}_v3"].corr(a.loc[valid,f"{field}_replay"]))
        tol=.001 if field not in {"sos_rank","d1_games"} else 0
        out.append(dict(season=y,metric=field,matched_rows=int(valid.sum()),
            matches_at_tolerance=int(delta.le(tol).sum()),tolerance=tol,
            legacy_mae=delta.mean(),legacy_max_abs_diff=delta.max(),legacy_pearson=corr,
            strict_vs_legacy_date_changed=int(strict_delta.abs().gt(1e-8).sum()),
            strict_delta_mae=strict_delta.abs().mean(),strict_delta_max_abs=strict_delta.abs().max()))
    return out


def main():
    mod=load_ratings()
    mod.MAX_ITERATIONS=75
    dtype={"team_id":str,"game_id":str,"opponent_id":str,"opp_id":str}
    games=pd.read_csv(GAMES,dtype=dtype)
    cutoff=pd.read_csv(RAW/"cutoff/eligibility.csv",usecols=["game_id","strict_include"],dtype=dtype)
    games=games.merge(cutoff,on="game_id",validate="many_to_one")
    legacy=pd.read_csv(V3,usecols=["season","team_id",*LEGACY_FIELDS],dtype=dtype)
    parity, stricts, broad, priors=[],[],[],[]
    for y in DEVELOPMENT:
        box=pd.read_csv(TEAM_BOXES/f"{y}.csv.gz",dtype=dtype)
        subset=games[games.season.eq(y)]
        anchor=date.fromisoformat(subset.selection_sunday_date.iloc[0])
        replay, p1=season_ratings(subset,box,anchor,mod)
        strict, p2=season_ratings(subset[subset.strict_include],box,anchor,mod)
        assert replay.d1_games.sum()-strict.d1_games.sum()==(~subset.strict_include).sum()
        parity.extend(compare(y,replay,legacy[legacy.season.eq(y)].drop(columns="season"),strict))
        strict.insert(0,"season",y)
        replay.insert(0,"season",y)
        stricts.append(strict)
        broad.append(replay)
        priors.extend(dict(season=y,scope=scope,**p) for scope,p in (("legacy_date_replay",p1),("strict",p2)))
        print(y,len(strict),int(strict.d1_games.sum()),flush=True)
    csv(DEST/"strict_rating_prototype.csv",pd.concat(stricts,ignore_index=True))
    csv(DEST/"legacy_date_replay.csv",pd.concat(broad,ignore_index=True))
    csv(RESULTS/"rating_parity_audit.csv",pd.DataFrame(parity))
    write_csv(RESULTS/"rating_prototype_priors.csv",priors)
    write_json(RESULTS/"rating_prototype_manifest.json",dict(
        cutoff_sha256=digest(RAW/"cutoff/eligibility.csv"),macfax_pure_replay_sha256=digest(REPLAY),
        status="research_prototype_v3_parity_not_assumed",
        known_differences=["mask-derived national averages instead of historical BPR/national settings",
            "paired verified D1 boxes only","no elevation or BPR prior","WAB fixed documented fallback HCA and sigma",
            "adjusted four factors initialized from national baselines","FFI uses current MacFax weights and research adjusted factors",
            "replayed SOS and WAB use the same in-memory cutoff opponent ratings"],
        publications=[str(p.relative_to(RAW)) for p in DEST.glob("*.csv")]))


if __name__=="__main__":
    main()
