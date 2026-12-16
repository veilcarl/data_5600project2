"""Parameterize Phase 5A geometry and Phase 5F game-form calculations."""
import numpy as np
import pandas as pd

from common14 import CB, CORE, DEV, HIST, KEY, P5I, flag, joined, load

GAME_FIELDS=["season","game_id","team_id","opp_id","game_date","selection_sunday_date","pts","opp_pts",
             "fga","opp_fga","possessions","team_adj_em","opp_adj_em","period_count","went_to_ot"]
geom=load(CB/"scripts/05a_existing_features.py","phase14b_boundary")
snap=load(P5I/"snapshots.py","phase14b_phase5f_geometry")

def inventory(table,years):
    return (table[table.season.isin(years) & flag(table.made_tournament)]
            .sort_values(KEY).reset_index(drop=True))[KEY]

def static(table,years):
    national=table[table.season.isin(years)].copy()
    national["replayed_wab_z"]=national.groupby("season").wab.transform(lambda x:(x-x.mean())/x.std(ddof=0))
    np.testing.assert_allclose(national.wab_z,national.replayed_wab_z.round(6),equal_nan=True,atol=1e-8,rtol=1e-8)
    rows=[]
    for _,year in national[~flag(national.is_reclassifying)].groupby("season",sort=True):
        floor,top,a,b,c,d,n=geom.boundary(year)
        p,e=year.adj_tempo,year.adj_em
        line=np.where(p<=b,top+(floor-top)*(p-a)/(b-a),np.where(p<c,floor,floor+(top-floor)*(p-c)/(d-c)))
        rows.append(year[KEY].assign(inside_trapezoid=(p.between(a,d)&e.ge(line)&e.le(top)).astype(int)))
    base=joined(inventory(table,years),national[KEY+CORE])
    base["log_seed"]=np.log(base.tournament_seed)
    return joined(base,pd.concat(rows,ignore_index=True))

def game_form(games,ratings):
    """Phase 5B mirror checks followed by the shared exact Phase 5F residual calculation."""
    key=["season","game_id","team_id"]
    assert not games.duplicated(key).any()
    assert games.game_date.le(games.selection_sunday_date).all()
    assert games.groupby(["season","game_id"]).size().eq(2).all()
    cols=key+["opp_id","pts","opp_pts","possessions","team_adj_em","opp_adj_em"]
    pair=games.merge(games[cols],left_on=["season","game_id","opp_id"],right_on=key,
                    suffixes=("","_mirror"),validate="one_to_one")
    assert pair.team_id.eq(pair.opp_id_mirror).all()
    assert pair.pts.eq(pair.opp_pts_mirror).all() and pair.opp_pts.eq(pair.pts_mirror).all()
    np.testing.assert_allclose(pair.possessions,pair.possessions_mirror,equal_nan=True,atol=1e-8,rtol=1e-8)
    np.testing.assert_allclose(pair.team_adj_em,pair.opp_adj_em_mirror,equal_nan=True,atol=1e-8,rtol=1e-8)
    # Original raw game residual used the ratings admitted in the same SQL export.
    # Verify parity to the respective rating scope before passing it to the reusable kernel.
    for side,col in (("team_id","team_adj_em"),("opp_id","opp_adj_em")):
        r=games[["season",side,col]].merge(ratings[KEY+["adj_em"]].rename(columns={"team_id":side}),
                                         on=["season",side],how="left",validate="many_to_one")
        np.testing.assert_allclose(r[col],r.adj_em,equal_nan=True,atol=1e-8,rtol=1e-8)
    out=snap.game_form(games,ratings)
    return out.rename(columns={"under10":"raw_under10","form_recent10":"game_recent10_change"})
