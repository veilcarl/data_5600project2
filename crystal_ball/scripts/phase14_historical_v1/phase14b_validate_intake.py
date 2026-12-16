#!/usr/bin/env python3
"""Validate predictor-only Phase 14B intake. Never load evaluation labels or fit models."""
import hashlib, json, sys
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

PIN = {'finalist_protocol.json':'ae66421480674d7119616cfb210bfbfac4b2f8cf49a3d29141c05b85748c0921',
       'fitted_parameters.json':'21f651221b50bd68ea67d298435d688c83595302ab366bfe7356692a5d3f10b3',
       'historical_input_contract.json':'8ea5d40768309b58be448859ba84a73796fe0be56db7bebac0910700a89677e0'}
YEARS = set(range(2022, 2027))
KEY = ['season','team_id']
FILES = ['predictors.csv','bracket_teams.csv','bracket_slots.csv','provenance.json']
def require(condition, message):
    if not condition: raise ValueError(message)
def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def graph(tt, ss):
    ids=set(tt.team_id); nodes={r.slot:r for r in ss.itertuples(index=False)}
    require(len(nodes)==len(ss)==67 and not ids.intersection(nodes),'Invalid slot identity/count')
    require(Counter(ss.stage)=={0:4,1:32,2:16,3:8,4:4,5:2,6:1},'Incorrect slot stage totals')
    require(tt.region.nunique()==4 and tt.region.notna().all(),'Expected four regions')
    seed=dict(zip(tt.team_id,tt.seed)); reg=dict(zip(tt.team_id,tt.region))
    for _,g in tt.groupby('region'):
        c=Counter(g.seed); require(set(c)==set(range(1,17)) and max(c.values())<=2,'Invalid regional seeds')
    leaves={t:{t} for t in ids}; used=Counter()
    for r in ss.sort_values(['stage','slot']).itertuples(index=False):
        require(r.a in leaves and r.b in leaves and r.a!=r.b,'Missing/cyclic/duplicate feeder: '+r.slot)
        for k in (r.a,r.b):
            used[k]+=1
            if k in nodes: require(nodes[k].stage==r.stage-1,'Wrong feeder stage: '+r.slot)
            else: require(r.stage in (0,1),'Late direct entrant: '+r.slot)
        l,h=leaves[r.a],leaves[r.b]; require(not l&h,'Overlapping subtrees: '+r.slot)
        leaves[r.slot]=l|h
        if r.stage<=4: require(len({reg[t] for t in l|h})==1,'Cross-region game before semifinal: '+r.slot)
        if r.stage==0: require(len(l)==len(h)==1 and len({seed[t] for t in l|h})==1,'Play-in seed mismatch')
        if r.stage==1: require(len({seed[t] for t in l})==len({seed[t] for t in h})==1 and seed[next(iter(l))]+seed[next(iter(h))]==17,'First-round seed pairing mismatch')
        if r.stage==4: require({seed[t] for t in l|h}==set(range(1,17)),'Regional final missing seeds')
    final=ss.loc[ss.stage.eq(6),'slot'].item()
    require(leaves[final]==ids and all(used[x]==1 for x in (ids|set(nodes))-{final}) and used[final]==0,'Invalid final or reused feeder')

def validate(root):
    raw=root/'crystal_ball/data/raw'; frozen=raw/'phase14_finalists_v1'; intake=raw/'phase14_historical_inputs_v1'
    for name,h in PIN.items(): require(sha(frozen/name)==h,'Frozen file changed: '+name)
    contract=json.loads((frozen/'historical_input_contract.json').read_text())
    required=set(contract['predictor_columns'])|set(KEY)
    for name in FILES: require((intake/name).is_file(),'Missing intake file: '+name)
    p=pd.read_csv(intake/'predictors.csv',dtype={'team_id':str}); t=pd.read_csv(intake/'bracket_teams.csv',dtype={'team_id':str,'region':str}); s=pd.read_csv(intake/'bracket_slots.csv',dtype={'slot':str,'a':str,'b':str})
    for d,cols in [(p,required),(t,{'season','team_id','region','seed'}),(s,{'season','slot','stage','a','b'})]:
        require(set(d.columns)==cols,'Unexpected/missing columns: '+str(sorted(set(d.columns)^cols)))
        require(set(d.season)==YEARS,'Unexpected seasons')
    for d in (p,t):
        require(d.team_id.str.fullmatch(r'[1-9][0-9]*').fillna(False).all(),'Noncanonical team IDs')
        require(not d.duplicated(KEY).any() and len(d)==340 and d.groupby('season').size().eq(68).all(),'Invalid field keys/count')
    for c in required-set(KEY):
        p[c]=pd.to_numeric(p[c],errors='raise'); require(not np.isinf(p[c]).any(),'Infinite value: '+c)
    require(p.tournament_seed.notna().all() and p.tournament_seed.isin(range(1,17)).all(),'Invalid tournament seeds')
    require(p.adj_em.notna().all(),'Missing AdjEM: fixed bracket slope cannot safely propagate')
    require(np.allclose(p.log_seed,np.log(p.tournament_seed),rtol=0,atol=1e-10),'log_seed mismatch')
    j=p.merge(t,on=KEY,validate='one_to_one'); require(len(j)==340 and j.seed.eq(j.tournament_seed).all(),'Topology/predictor seed or ID mismatch')
    for c in ['ap_ranked','pre_unranked_top2','inside_trapezoid']:
        require(p[c].dropna().isin([0,1]).all(),'Invalid indicator: '+c)
    require(p.ap_poll_week6.dropna().isin(range(1,27)).all(),'Invalid encoded AP rank')
    a=p.ap_poll_week6.notna()&p.ap_ranked.notna(); require(p.loc[a,'ap_ranked'].eq(p.loc[a,'ap_poll_week6'].le(25).astype(int)).all(),'AP indicator/rank mismatch')
    require(not (p.pre_unranked_top2.eq(1)&p.tournament_seed.gt(2)).any(),'Preseason indicator inconsistent with seed')
    for c in ['ft_pct','raw_under10','pq_retained']:
        require(p[c].dropna().between(0,1).all(),'Out-of-range fraction: '+c)
    for y in sorted(YEARS): graph(t[t.season.eq(y)],s[s.season.eq(y)])
    prov=json.loads((intake/'provenance.json').read_text())
    require(prov.get('reserved_outcomes_used') is False,'Missing outcome firewall attestation')
    require(prov.get('definition_replay_passed') is True,'Development definition replay not passed')
    require(prov.get('announced_topology_verified') is True,'Announced topology not verified')
    require(isinstance(prov.get('feature_sources'),dict) and required-set(KEY)<=set(prov['feature_sources']),'Incomplete feature provenance')
    for c in required-set(KEY): require(bool(prov['feature_sources'][c]),'Empty source entry: '+c)
    require(isinstance(prov.get('limitations'),list),'Missing limitations ledger')
    hashes={n:sha(intake/n) for n in FILES}; require(prov.get('input_sha256')=={n:hashes[n] for n in FILES[:3]},'Intake hash mismatch')
    coverage=p.groupby('season')[sorted(required-set(KEY))].count().T
    report={'structural_checks_passed':True,'provenance_attestations_present':True,'source_truth_independently_verified_by_validator':False,'rows':len(p),'slots':len(s),'years':sorted(YEARS),'frozen_sha256':PIN,'intake_sha256':hashes,'missing_by_season':{c:{str(y):int(68-coverage.loc[c,y]) for y in sorted(YEARS)} for c in coverage.index},'reserved_outcomes_read_by_validator':False,'limitations':prov['limitations']}
    (intake/'intake_validation.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Phase 14B intake structural validation passed. No outcomes read.'); print('Available values per year (out of 68):\n'+coverage.to_string()); print(json.dumps(report,indent=2))

if __name__=='__main__':
    root=next((p for p in [Path.cwd(),*Path.cwd().parents] if (p/'crystal_ball').is_dir()),None)
    require(root is not None,'Run from the regression project directory')
    validate(root)
