"""Build comparable legacy, date-inclusive research, and strict research predictors."""
import numpy as np
import pandas as pd

from settings import CB, GAMES, KAGGLE, KEY, OUT, RAW, RELEASE, V3, YEARS, development, flag, load, merge, output, read

RATINGS = ["adj_o","adj_d","adj_em","adj_tempo","adj_efg_pct","adj_opp_efg_pct","adj_tov_pct",
           "adj_opp_tov_pct","adj_orb_pct","adj_drb_pct","adj_ftr","adj_opp_ftr","ffi_adj","wab",
           "sos_rank","d1_games"]
SIDES = ["season","game_id","team_id"]
GAME_COLUMNS = SIDES+["game_date","opp_id","pts","opp_pts","possessions","fga","opp_fga"]


def raw_team_shooting(game_sides, team_boxes):
    raw = game_sides[SIDES+["opp_id","game_date","pts","opp_pts"]].merge(
        team_boxes,on=SIDES,how="left",validate="one_to_one")
    same = raw.pts.eq(raw.box_points) & raw.opp_id.eq(raw.opponent_id) & raw.game_date.eq(raw.box_date)
    valid = (same & raw.box_fga.gt(0) & raw.box_fgm.le(raw.box_fga) & raw.box_ftm.le(raw.box_fta) &
              raw.box_3m.le(raw.box_3a) & raw.box_3a.le(raw.box_fga) &
              (2*raw.box_fgm+raw.box_3m+raw.box_ftm).eq(raw.pts))
    raw["box_verified"] = valid
    value = ["box_fgm","box_fga","box_ftm","box_fta","box_3m","box_3a"]
    raw[value] = raw[value].where(valid, np.nan)
    grouped = raw.groupby(KEY,as_index=False).agg(n=("game_id","size"), paired_box_fraction=("box_verified","mean"),
        points_pg=("pts","mean"),points_allowed_pg=("opp_pts","mean"),
        wins=("pts",lambda part:(part>raw.loc[part.index,"opp_pts"]).sum()),
        **{k:(k,"sum") for k in value})
    gate=grouped.paired_box_fraction.ge(.9)
    grouped["ft_d1"]=(grouped.box_ftm/grouped.box_fta.replace(0,np.nan)).where(gate)
    grouped["fg3_d1"]=(grouped.box_3m/grouped.box_3a.replace(0,np.nan)).where(gate)
    grouped["efg_d1"]=((grouped.box_fgm+.5*grouped.box_3m)/grouped.box_fga.replace(0,np.nan)).where(gate)
    grouped["raw_win_pct"]=grouped.wins/grouped.n
    return grouped[KEY+["ft_d1","fg3_d1","efg_d1","paired_box_fraction","points_pg","points_allowed_pg","raw_win_pct"]]


def geometry(t, boundary):
    parts=[]
    for _,n in t.groupby("season",sort=True):
        g=n.copy()
        floor,top,a,b,c,d,_=boundary(g)
        pace=g.adj_tempo.to_numpy()
        em=g.adj_em.to_numpy()
        threshold=np.where(pace<=b,top+(floor-top)*(pace-a)/(b-a),np.where(pace<c,floor,floor+(top-floor)*(pace-c)/(d-c)))
        g["trap"]=( (pace>=a)&(pace<=d)&(em>=threshold)&(em<=top)).astype(int)
        g["trap_margin"]=np.where((pace>=a)&(pace<=d),em-threshold,np.nan)
        for col, sign in (("adj_o",1),("adj_d",-1),("adj_tempo",1),("adj_em",1),("wab",1)):
            g[col+"_z"]=sign*(g[col]-g[col].mean())/g[col].std(ddof=0)
        g["balance_floor"] = g[["adj_o_z","adj_d_z"]].min(axis=1)
        parts.append(g.drop(columns=["is_reclassifying"]))
    return pd.concat(parts,ignore_index=True)


def game_form(games, ratings):
    same=ratings[KEY+["adj_em"]]
    g=games.merge(same,on=KEY,how="left",validate="many_to_one").merge(
       same.rename(columns={"team_id":"opp_id","adj_em":"opp_em"}),on=["season","opp_id"],how="left",validate="many_to_one")
    valid=g.possessions.gt(0)&g.fga.gt(0)&g.opp_fga.gt(0)&g.adj_em.notna()&g.opp_em.notna()
    g["residual"]=(100*(g.pts-g.opp_pts)/g.possessions+g.opp_em-g.adj_em).where(valid)
    result=[]
    for (year,team),d in g.sort_values(["game_date","game_id"]).groupby(KEY):
        s=d.residual.dropna()
        share=len(s)/len(d)
        row=dict(season=year,team_id=team,form_coverage=share,under10=None,form_recent10=None)
        if len(s)>=10 and share>=.9:
            row["under10"]=float((s < -10).mean())
            span=d.loc[d.game_date.ge(d.game_date.iloc[-10]),"residual"]
            if span.notna().mean()>=.9:
                row["form_recent10"]=float(span.mean()-s.mean())
        result.append(row)
    return pd.DataFrame(result)


def conference_lane(events, scope, ratings, games):
    staged=events[events.game_status.ne("verified_administrative_event")].copy()
    g=games[games.is_home.eq(True)][["game_id","possessions"]]
    sec = staged.merge(g, on="game_id",how="left",validate="many_to_one")
    results=[]
    marked = scope.set_index("game_id").strict_include
    for side,opp,coef in (("winner_id","loser_id",1),("loser_id","winner_id",-1)):
        k=sec.rename(columns={side:"team_id",opp:"opponent"})
        k=k[k.team_id.notna()].copy()
        k["own_margin"]=coef*k.margin
        k["win"]=int(coef==1)
        k["valid"]=k.game_id.isin(marked[marked].index)
        k=k.merge(ratings[KEY+["adj_em"]].rename(columns={"team_id":"opponent"}),on=["season","opponent"],how="left",validate="many_to_one")
        k["adjusted_margin"]=100*k.own_margin/k.possessions.where(k.possessions.gt(0))+k.adj_em
        results.append(k)
    x=pd.concat(results,ignore_index=True).sort_values(["date","game_id"])
    parts=[]
    for (y,t),d in x.groupby(KEY):
        valid = d[d.valid]
        verified = len(valid)==len(d) and len(valid)>0
        first = d.iloc[0]
        first_known = first.valid and d.date.eq(first.date).sum()==1
        parts.append(dict(season=y,team_id=int(t),conf_first_loss=(1-int(first.win)) if first_known else None,
            conf_wins=int(valid.win.sum()) if verified else None,
            conf_margin=valid.own_margin.mean() if verified else None,
            conf_adjusted100=valid.adjusted_margin.mean() if verified and valid.adjusted_margin.notna().mean()>=.9 else None))
    return pd.DataFrame(parts)


def main():
    a=read(V3,KEY+RATINGS+["is_reclassifying","made_tournament","tournament_seed","ft_pct"])
    a=development(a)
    field=a[flag(a.made_tournament).eq(True)][KEY+["tournament_seed"]].sort_values(KEY).reset_index(drop=True)
    population=a[KEY+["is_reclassifying"]]
    a_orig=a[KEY+["ft_pct"]].rename(columns={"ft_pct":"stored_legacy_ft"})
    table=a[KEY+RATINGS+["is_reclassifying"]]
    train_only=flag(table.is_reclassifying).eq(False)
    assert train_only.notna().all()
    bracket=load(CB/"scripts/05a_existing_features.py","phase5f_geometry")
    games=read(GAMES,GAME_COLUMNS+["is_home"])
    games["is_home"]=flag(games.is_home)
    cut=read(RELEASE/"cutoff/eligibility.csv",["game_id","strict_include"])
    cut["strict_include"]=flag(cut.strict_include).eq(True)
    assert len(cut)==games.game_id.nunique()
    broad=cut.assign(strict_include=True)
    strict_ids=set(cut.loc[cut.strict_include,"game_id"])
    team_boxes=pd.concat([read(RELEASE/f"team_boxes/{y}.csv.gz",SIDES+
                       ["opponent_id","game_date","pts","fga","fgm","fta","ftm","fg3m","fg3a"])
        for y in YEARS],ignore_index=True).rename(columns={"game_date":"box_date","pts":"box_points","fga":"box_fga",
              "fgm":"box_fgm","ftm":"box_ftm","fta":"box_fta","fg3m":"box_3m","fg3a":"box_3a"})
    conf=read(KAGGLE/"conference_event_reconciliation.csv",
        ["season","date","winner_id","loser_id","margin","game_id","game_status"])
    lane_frames={}
    slices=[]
    for label,ratings,g,mask in (
        ("A",table,games,broad),
        ("B",merge(read(RELEASE/"ratings/legacy_date_replay.csv",KEY+RATINGS),population),games,broad),
        ("C",merge(read(RELEASE/"ratings/strict_rating_prototype.csv",KEY+RATINGS),population),
             games[games.game_id.isin(strict_ids)],cut)):
        nat=ratings[flag(ratings.is_reclassifying).eq(False)].copy()
        line=geometry(nat,bracket.boundary)
        shots=raw_team_shooting(g,team_boxes)
        form=game_form(g,ratings)
        lane=merge(merge(merge(field,line),shots),form)
        if label=="A":
            lane=merge(lane,a_orig)
        if label in ("B","C"):
            # Conference result ordering and verified scores are the same source in both lanes.
            lane=merge(lane,conference_lane(conf,mask,ratings,g))
        assert len(lane)==1070
        lane_frames[label]=lane
        slices.append(lane.assign(snapshot=label))
        print("snapshot",label,len(g),flush=True)
    output(RAW/"snapshot_features.csv",pd.concat(slices,ignore_index=True))
    stats=[]
    for early, late in (("A","B"),("B","C")):
        a,b=(lane_frames[k].set_index(KEY) for k in (early,late))
        for column in sorted(set(a)&set(b)-{"tournament_seed"}):
            delta=b[column]-a[column]
            stats.append(dict(earlier=early,later=late,feature=column,matched=int(delta.notna().sum()),
                coverage_earlier=int(a[column].notna().sum()),coverage_later=int(b[column].notna().sum()),
                changed=int(delta.abs().gt(1e-8).sum()),absolute_mean=delta.abs().mean(),max_absolute=delta.abs().max()))
    for label,t in lane_frames.items():
        old=read(CB/"results/phase5_diagnostics/diagnostic_features.csv",KEY+["inside_trapezoid","raw_under10","game_recent10_change"])
        joined=t.merge(old,on=KEY)
        if label=="A":
            np.testing.assert_allclose(joined.trap,joined.inside_trapezoid,atol=1e-8,equal_nan=True)
            np.testing.assert_allclose(joined.under10,joined.raw_under10,atol=1e-8,equal_nan=True)
            np.testing.assert_allclose(joined.form_recent10,joined.game_recent10_change,atol=1e-8,equal_nan=True)
    output(OUT/"snapshot_feature_differences.csv",pd.DataFrame(stats))


if __name__ == "__main__":
    main()
