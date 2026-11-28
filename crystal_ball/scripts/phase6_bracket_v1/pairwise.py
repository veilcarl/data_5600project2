"""Development tournament results and antisymmetric matchup calibration."""
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import expit

from inventory import PAIR_MIN_YEARS, PAIR_RIDGE, PAIR_UNITS
from paths import STRENGTH, weighted
from phase6 import KAGGLE, KEY, OLD_PRIVATE, PRIVATE, SOURCE, STAGES, STAGE_TOTALS, YEARS, output, read, restrict_rows

NO_CONTEST = (2021,"228","337")  # Oregon administratively advanced over VCU.


def results(graphs):
    records = {y:{} for y in YEARS}
    identity = read(KAGGLE/"team_crosswalk.csv",["season","kaggle_team_id","macfax_team_id","status"])
    mapping={(r.season,int(r.kaggle_team_id)):str(r.macfax_team_id)
             for r in identity[identity.status.eq("matched")].itertuples()}
    for r in restrict_rows(SOURCE/"MNCAATourneyCompactResults.csv"):
        y=int(r["Season"])
        a,b=(mapping[y,int(r[k])] for k in ("WTeamID","LTeamID"))
        assert int(r["WScore"])>int(r["LScore"])
        g,_,_=graphs[y]
        assert {a,b}<=set(g.teams)
        slot=g.matchup(a,b)
        assert slot not in records[y]
        records[y][slot]=(a,b,False)
    y,a,b=NO_CONTEST
    g,_,_=graphs[y]
    skip=g.matchup(a,b)
    assert g.by_slot[skip].stage==1 and skip not in records[y]
    records[y][skip]=(a,b,True)

    game_rows=[]
    targets=[]
    phase5=read(OLD_PRIVATE/"evaluation_labels.csv")
    for year,(g,team,_) in graphs.items():
        assert set(records[year])==set(g.by_slot)
        truth=np.zeros((len(g.teams),len(STAGES)),dtype=bool)
        truth[:,0]=True
        advanced={t:t for t in g.teams}
        for n in g.nodes:
            win,lose,admin=records[year][n.slot]
            assert {advanced[n.a],advanced[n.b]}=={win,lose}
            advanced[n.slot]=win
            truth[g.index[win],n.stage]=True
            if n.stage==0:
                truth[g.index[lose],0]=False
            game_rows.append(dict(season=year,slot=n.slot,stage=n.stage,winner=win,loser=lose,administrative=admin))
        assert (truth.sum(axis=0)==STAGE_TOTALS).all()
        assert (truth[:,1:]<=truth[:,:-1]).all()
        targets.append(pd.concat([team[KEY],pd.DataFrame(truth,columns=list(STAGES))],axis=1))
    target=pd.concat(targets,ignore_index=True)
    check=target.merge(phase5,on=KEY,validate="one_to_one")
    assert check.champion.eq(check.y).all() and check.f4_x.eq(check.f4_y).all()
    game=pd.DataFrame(game_rows)
    assert len(game)==1054 and game.administrative.sum()==1
    output(PRIVATE/"development_slot_outcomes.csv",game)
    output(PRIVATE/"development_round_outcomes.csv",target)
    return game,target


def pair_scope(pool,season,mode):
    assert mode in {"loso","forward"}
    use=tuple(x for x in pool if x!=season and (mode=="loso" or x<season))
    assert season not in use
    return use


def fit_slope(winner_gap,unit,ridge=PAIR_RIDGE):
    x=np.asarray(winner_gap,dtype=float)/unit
    assert len(x)>0 and np.isfinite(x).all()

    def gradient(beta):
        return ridge*beta - x@expit(-beta*x)

    if gradient(0.)>=0.:
        return 0.
    high=1.
    while gradient(high)<0.:
        high*=2.
    return brentq(gradient,0.,high)/unit


class Pairwise:
    def __init__(self,graphs,vectors,game):
        self.graphs=graphs
        self.vectors=vectors
        self.games={}
        for y,d in game[~game.administrative].groupby("season"):
            idx=graphs[y][0].index
            self.games[y]=tuple(np.array([idx[x] for x in d[c]]) for c in ("winner","loser"))
        self.gaps={(y,k):s[a]-s[b] for y,(a,b) in self.games.items() for k,s in self.vectors[y].items()
                   if np.isfinite(s).all()}
        self.audit={}

    @lru_cache(maxsize=None)
    def estimate(self,kind,seasons):
        assert kind in PAIR_UNITS and set(seasons)<=set(YEARS)
        if len(seasons)<PAIR_MIN_YEARS:
            return STRENGTH[kind][2],0,"fixed_early_fallback"
        gaps=np.concatenate([self.gaps[y,kind] for y in seasons])
        return fit_slope(gaps,PAIR_UNITS[kind]),len(gaps),"fitted"

    def slope(self,kind,season,scope,mode):
        assert season not in scope and (mode=="loso" or all(t<season for t in scope))
        b,n,source=self.estimate(kind,scope)
        self.audit[kind,season,scope,mode]=dict(strength=kind,season=season,validation=mode,train_years="|".join(map(str,scope)),
             n_seasons=len(scope),competitive_training_games=n,slope=b,fit_status=source,
             outer_or_inner_training_excludes_feature_season=True)
        return b

    @lru_cache(maxsize=None)
    def probabilities(self,kind,season,slope):
        g,_,_=self.graphs[season]
        return weighted(g,self.vectors[season][kind],slope)

    def features(self,kind,season,pool,mode):
        scope=pair_scope(pool,season,mode)
        return self.probabilities(kind,season,self.slope(kind,season,scope,mode))

    def scores(self,kind,season,slope):
        a,b=self.games[season]
        canonical=np.where(a<b,a,b)
        other=np.where(a<b,b,a)
        s=self.vectors[season][kind]
        p=expit(slope*(s[canonical]-s[other]))
        np.testing.assert_allclose(p+expit(slope*(s[other]-s[canonical])),1.,rtol=0,atol=1e-14)
        return p,(a<b).astype(int)


def compare(pair,outer):
    all_games=[]
    scores=[]
    for mode in ("loso","forward"):
        for train,(y,) in outer(YEARS,mode,8):
            for k,(_,_,fixed) in STRENGTH.items():
                if k=="rank7" or (y,k) not in pair.gaps:
                    continue
                arms=[("fixed",fixed)]
                if k!="seed":
                    arms.append(("learned",pair.slope(k,y,pair_scope(train,y,mode),mode)))
                for arm,slope in arms:
                    p,v=pair.scores(k,y,slope)
                    q=np.clip(p,1e-15,1-1e-15)
                    ls=-(v*np.log(q)+(1-v)*np.log1p(-q))
                    fav=np.maximum(p,1-p)
                    won=np.where(p>=.5,v,1-v)
                    all_games.append(pd.DataFrame(dict(mode=mode,arm=arm,strength=k,season=y,probability=p,
                                                        target=v,favorite_probability=fav,favorite_won=won)))
                    scores.append(dict(validation=mode,strength=k,arm=arm,season=y,n_games=len(p),
                                       log_loss=ls.mean(),brier=((p-v)**2).mean(),slope=slope))
    games=pd.concat(all_games,ignore_index=True)
    per=pd.DataFrame(scores)
    aggregate=[]
    for (mode,k,arm),d in per.groupby(["validation","strength","arm"],sort=True):
        aggregate.append(dict(validation=mode,strength=k,arm=arm,seasons=len(d),games=d.n_games.sum(),
                              log_loss=np.average(d.log_loss,weights=d.n_games),brier=np.average(d.brier,weights=d.n_games),
                              slope_min=d.slope.min(),slope_max=d.slope.max()))
    games["bin"]=pd.cut(games.favorite_probability,[.5,.55,.60,.70,.80,.90,1.],include_lowest=True)
    cal=games.groupby(["mode","strength","arm","bin"],observed=True,as_index=False).agg(
        games=("favorite_won","size"),predicted=("favorite_probability","mean"),observed=("favorite_won","mean"))
    calibration=cal.assign(gap=lambda t:abs(t.predicted-t.observed))
    output(PRIVATE/"pairwise_oof_predictions.csv",games)
    return per,pd.DataFrame(aggregate),calibration
