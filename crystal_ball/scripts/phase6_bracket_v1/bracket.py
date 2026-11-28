"""Validate announced topology and propagate match probabilities on binary trees."""
from collections import Counter
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import expit

from phase6 import CB, KAGGLE, KEY, OUT, P5_PREDICTORS, RESTRICTED_YEARS, SOURCE, STAGE_TOTALS, YEARS, output, read, restrict_rows


@dataclass(frozen=True)
class Node:
    slot: str
    stage: int
    a: str
    b: str


class Bracket:
    def __init__(self, teams, nodes):
        self.teams = tuple(teams)
        assert len(set(self.teams)) == len(self.teams)
        self.index = {t:i for i,t in enumerate(self.teams)}
        self.nodes = tuple(sorted(nodes,key=lambda n:(n.stage,n.slot)))
        self.by_slot = {n.slot:n for n in self.nodes}
        assert len(self.nodes)==len(self.by_slot)==len(self.teams)-1
        assert not set(self.by_slot).intersection(self.index)
        self.parent = {}
        for n in self.nodes:
            for key in (n.a,n.b):
                assert key in self.index or key in self.by_slot,key
                assert key not in self.parent,key
                assert key in self.index or self.by_slot[key].stage==n.stage-1, (key,n)
                self.parent[key]=n.slot
        roots=set(self.by_slot)-set(self.parent)
        assert len(roots)==1 and set(self.index)<=set(self.parent)
        self.root=roots.pop()
        self.depth=self.by_slot[self.root].stage
        self.leaves={key:np.array([i]) for key,i in self.index.items()}
        for n in self.nodes:
            self.leaves[n.slot]=np.r_[self.leaves[n.a], self.leaves[n.b]]
        assert sorted(self.leaves[self.root])==list(range(len(self.teams)))

    def route(self,team):
        while team in self.parent:
            slot=self.parent[team]
            n=self.by_slot[slot]
            yield n,n.b if team==n.a else n.a
            team=slot

    def matchup(self,a,b):
        for n,sibling in self.route(a):
            if self.index[b] in self.leaves[sibling]:
                return n.slot
        raise ValueError((a,b))

    def propagate(self,scores,slope,details=True):
        scores=np.asarray(scores,dtype=float)
        assert scores.shape==(len(self.teams),) and np.isfinite(scores).all()
        assert np.isfinite(slope) and slope>=0
        win={t:np.ones(1) for t in self.teams}
        support=np.zeros((len(self.teams),self.depth+1))
        support[:,0]=1.
        survival=np.full_like(support,np.nan)
        expected=np.full_like(support,np.nan)
        elite=np.full_like(support,np.nan)
        top=np.sort(scores)[-min(10,len(scores))]
        for n in self.nodes:
            a,b=self.leaves[n.a],self.leaves[n.b]
            l,r=win[n.a],win[n.b]
            pair=expit(slope*(scores[a,None]-scores[b][None,:]))
            la,rb=pair@r,(1-pair).T@l
            win[n.slot]=np.r_[l*la,r*rb]
            idx=self.leaves[n.slot]
            support[idx,n.stage]=win[n.slot]
            if details:
                survival[idx,n.stage]=np.r_[la,rb]
                expected[idx,n.stage]=np.r_[np.full(len(a),r@scores[b]),np.full(len(b),l@scores[a])]
                elite[idx,n.stage]=np.r_[np.full(len(a),r@(scores[b]>=top)),np.full(len(b),l@(scores[a]>=top))]
            assert abs(win[n.slot].sum()-1)<1e-12
        return support,survival,expected,elite

    def simulation(self,scores,slope,draws=50000,seed=56006):
        rng=np.random.default_rng(seed)
        wins={t:np.full(draws,i) for t,i in self.index.items()}
        for n in self.nodes:
            a,b=wins[n.a],wins[n.b]
            wins[n.slot]=np.where(rng.random(draws)<expit(slope*(scores[a]-scores[b])),a,b)
        return np.bincount(wins[self.root],minlength=len(self.teams))/draws


def tables():
    teams=read(KAGGLE/"bracket_teams.csv")
    slots=read(KAGGLE/"bracket_slots.csv",["season","slot","game_round","historical_round_label","regions",
                "input_a_type","input_a","input_b_type","input_b","winner_to","potential_entrants",
                "scheduled_site","site_options","site_source","field_status"])
    return teams,slots


def tree(teams,slots):
    def key(typ,value):
        assert typ in {"team","feeder_slot"}
        return str(int(value)) if typ=="team" else value
    return Bracket((str(t) for t in sorted(teams.team_id)),[
        Node(r.slot,int(r.game_round),key(r.input_a_type,r.input_a),key(r.input_b_type,r.input_b))
        for r in slots.itertuples(index=False)])


def graph_data(validate=False):
    teams, slots=tables()
    result={}
    for y in YEARS:
        tt=teams[teams.season.eq(y)].sort_values("team_id").reset_index(drop=True)
        ss=slots[slots.season.eq(y)].copy()
        result[y]=tree(tt,ss),tt,ss
    if validate:
        validate_graphs(teams,slots,result)
    return result


def canonical(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def validate_graphs(teams,slots,graphs):
    keys=read(P5_PREDICTORS, KEY+["tournament_seed"])
    pd.testing.assert_series_equal(teams.merge(keys,on=KEY,validate="one_to_one")["seed"],
                                 teams.merge(keys,on=KEY,validate="one_to_one").tournament_seed,check_names=False,check_dtype=False)
    assert len(teams)==1070 and len(slots)==1054 and set(teams.season)==set(YEARS)==set(slots.season)
    catalog=read(KAGGLE/"bracket_seed_paths.csv")
    expected={(r.season,str(r.team_id),r.game_round):r.potential_slot for r in catalog.itertuples()}
    assert len(expected)==len(catalog) and catalog.reference_slot_matches.all()
    season_docs={int(r["Season"]):r for r in restrict_rows(SOURCE/"MSeasons.csv")}
    slot_docs={(int(r["Season"]),r["Slot"]): {r["StrongSeed"],r["WeakSeed"]}
               for r in restrict_rows(SOURCE/"MNCAATourneySlots.csv")}
    seeds={(int(r["Season"]),r["Seed"]) for r in restrict_rows(SOURCE/"MNCAATourneySeeds.csv")}
    identity=read(KAGGLE/"team_crosswalk.csv",["season","macfax_team_id","kaggle_team_id","status"])
    assert teams.merge(identity[identity.status.eq("matched")],left_on=KEY,
                        right_on=["season","macfax_team_id"],validate="one_to_one").shape[0]==1070
    independent=read(CB/"results/phase5_expansion_v1/kaggle_bracket_validation.csv").set_index("season")
    announced=read(CB/"results/phase5_expansion_v1/announced_bracket_coverage.csv").set_index("season")
    rows=[]
    compared=set()
    for year,(g,tt,ss) in graphs.items():
        assert len(tt)==(65 if year<=2010 else 68)
        status="independent_announced_parity" if year in RESTRICTED_YEARS else "retrospective_kaggle_topology"
        assert set(tt.field_status)==set(ss.field_status)=={status}
        assert independent.loc[year,"status"]==status
        assert independent.loc[year,"independent_nodes"]==(len(ss) if year in RESTRICTED_YEARS else 0)
        assert bool(announced.loc[year,"entrants"])==(year in RESTRICTED_YEARS)
        assert not ((ss.scheduled_site.notna()|ss.site_options.notna()) & ss.site_source.isna()).any()
        if year not in RESTRICTED_YEARS:
            assert ss.scheduled_site.isna().all() and ss.site_options.isna().all()
        assert Counter(n.stage for n in g.nodes)==dict(enumerate([1 if year<=2010 else 4,32,16,8,4,2,1]))
        assert g.root=="R6CH"
        tmap={str(r.team_id):r.kaggle_seed for r in tt.itertuples()}
        pairings=[]
        for n in g.nodes:
            counterpart={tmap.get(k,k) for k in (n.a,n.b)}
            assert counterpart==slot_docs[year,n.slot]
            row=ss[ss.slot.eq(n.slot)].iloc[0]
            assert row.potential_entrants==len(g.leaves[n.slot])
            assert (g.parent.get(n.slot) or "")==(row.winner_to if pd.notna(row.winner_to) else "")
            if n.stage==0:
                assert all(k in tmap for k in (n.a,n.b)) and counterpart=={n.slot+"a",n.slot+"b"}
                assert row.historical_round_label==("Opening Round" if year<=2010 else "First Four")
            if n.stage==5:
                reg={canonical(season_docs[year]["Region"+c]) for c in n.slot[2:]}
                assert {canonical(a) for a in row.regions.split("|")}==reg
                pairings.append(row.regions)
        for item in tt.itertuples():
            seed=item.kaggle_seed
            assert (year,seed) in seeds and item.seed==int(seed[1:3])
            assert canonical(item.region)==canonical(season_docs[year]["Region"+seed[0]])
            route=list(g.route(str(item.team_id)))
            assert [n.stage for n,_ in route]==list(range(0 if len(seed)>3 else 1,7))
            assert pd.notna(item.play_in_slot)==(len(seed)>3)
            assert item.first_main_slot==next(n.slot for n,_ in route if n.stage==1)
            if len(seed)>3:
                assert item.play_in_slot==route[0][0].slot
            for n,_ in route:
                key=(year,str(item.team_id),n.stage)
                assert expected[key]==n.slot
                compared.add(key)
        rows.append(dict(season=year,entrants=len(tt),slots=len(ss),play_ins=sum(n.stage==0 for n in g.nodes),
                         field_status=status,pairings=" / ".join(pairings),known_fixed_sites=int(ss.scheduled_site.notna().sum()),
                         site_options_only=int((ss.scheduled_site.isna()&ss.site_options.notna()).sum()),
                         championship_roots=1,acyclic=True,all_unique_paths=True))
    assert compared==set(expected)
    output(OUT/"topology_validation.csv",pd.DataFrame(rows))


def assert_probabilities(p,totals=STAGE_TOTALS):
    assert (np.diff(p,axis=1)<=1e-12).all()
    assert (p>=0).all() and (p<=1+1e-12).all()
    np.testing.assert_allclose(p.sum(axis=0),totals,rtol=0,atol=1e-10)
