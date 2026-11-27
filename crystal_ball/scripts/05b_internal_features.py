"""Phase 5 internal features: development-only, no database writes.
Run from repository root. Requires pandas, numpy, matplotlib and Phase 2/4 scripts.
"""
import os
for v in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']: os.environ[v]='1'
import argparse, hashlib, importlib.util, json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
K=['season','team_id']; G=['season','game_id','team_id']; YEARS=[y for y in range(2005,2022) if y!=2020]
Q=.90

def load_module(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def flags(x):
    assert x.astype(str).str.lower().isin(['t','f','true','false']).all()
    return x.astype(str).str.lower().isin(['t','true'])

def hashfile(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def game_features(g):
    assert set(g.season)==set(YEARS) and not g.duplicated(G).any()
    assert (g.game_date<=g.selection_sunday_date).all()
    assert (g.groupby(['season','game_id']).size()==2).all()
    opp=g.merge(g[G+['opp_id','pts','opp_pts','possessions','team_adj_em','opp_adj_em']],left_on=['season','game_id','opp_id'],right_on=G,suffixes=('','_mirror'),validate='one_to_one')
    assert len(opp)==len(g) and (opp.team_id==opp.opp_id_mirror).all() and (opp.pts==opp.opp_pts_mirror).all() and (opp.opp_pts==opp.pts_mirror).all()
    np.testing.assert_allclose(opp.possessions,opp.possessions_mirror,equal_nan=True)
    np.testing.assert_allclose(opp.team_adj_em,opp.opp_adj_em_mirror,equal_nan=True)
    g=g.copy();g['valid']=g.possessions.gt(0)&g.fga.gt(0)&g.opp_fga.gt(0)&g.opp_adj_em.notna()&g.team_adj_em.notna()
    g['resid']=((g.pts-g.opp_pts)*100/g.possessions+g.opp_adj_em-g.team_adj_em).where(g.valid)
    # Selection-Sunday retrospective adjustment, NOT pregame forecast. No venue term (historical location reliability).
    rows=[]
    for key,x in g.groupby(K,sort=False):
        x=x.sort_values('game_date');r=x.resid.dropna();n=len(x);cov=len(r)/n
        a=dict(zip(K,key),game_n=n,game_valid_n=len(r),game_coverage=cov,game_same_date_rows=int(x.duplicated('game_date',False).sum()),game_recent5_n=0,game_recent10_n=0,game_recent15_n=0)
        if cov>=Q and len(r)>=10:
            a.update(game_resid_mean=r.mean(),game_resid_sd=r.std(ddof=0),game_downside_rms=np.sqrt(np.mean(np.minimum(r,0)**2)),game_resid_q10=r.quantile(.1),game_under10_share=(r<-10).mean())
            for k in (5,10,15):
                if n>=k:
                    v=x[x.game_date>=x.game_date.iloc[-k]];z=v.resid.dropna();a[f'game_recent{k}_n']=len(v)
                    if len(z)/len(v)>=Q:
                        a[f'game_recent{k}_resid']=z.mean();a[f'game_recent{k}_change']=z.mean()-r.mean()
            for k in (25,50):
                v=x[x.opp_rank_adj_em<=k];z=v.resid.dropna();a[f'game_top{k}_n']=len(v)
                if len(v)>=3 and len(z)/len(v)>=Q:
                    a[f'game_top{k}_resid']=z.mean();a[f'game_top{k}_win_pct']=(v.pts>v.opp_pts).mean()
        rows.append(a)
    return pd.DataFrame(rows),g

def roster_features(g,t,p):
    # Keep previous seasons, including 2020, solely for prior-year identity/production.
    t=t[t.season<=2021].copy();p=p[p.season<=2021].copy();t['pre']=flags(t.pre_cutoff);p['pre']=flags(p.pre_cutoff)
    assert not t.duplicated(G).any() and not p.duplicated(G+['player_id']).any()
    assert p[['minutes','points','player_id']].notna().all().all() and (p[['minutes','points']]>=0).all().all()
    assert p.merge(t[G+['pre']],on=G,how='left',suffixes=('','_team'),validate='many_to_one').eval('pre == pre_team').all()
    # The supplemental NCAA file only contains 2023/24, so it is excluded here.
    agg=p.groupby(G,as_index=False).agg(player_minutes=('minutes','sum'),player_points=('points','sum'))
    q=t.merge(agg,on=G,how='left',validate='one_to_one');q['minute_valid']=q.periods.ge(2)&(q.player_minutes-(200+25*(q.periods-2))).abs().le(5)
    cur=q[q.pre & q.season.isin(YEARS)].merge(g[G+['pts','game_date']],on=G,how='inner',validate='one_to_one',suffixes=('','_game'))
    assert len(cur)==len(g) and (cur.game_date==cur.game_date_game).all()
    cur['score_valid']=cur.player_points.eq(cur.pts);cur['valid']=cur.minute_valid&cur.score_valid
    allprior=q.groupby(K).minute_valid.mean().to_dict()
    # Prior team presence from prior-year observed positive minutes only. No following-season linkage.
    prev=p[p.minutes>0].groupby(K+['player_id'],as_index=False).agg(prior_minutes=('minutes','sum'),prior_points=('points','sum'));prev.season+=1
    valid=p.merge(cur[G+['valid']],on=G,how='inner',validate='many_to_one');valid=valid[valid.valid & (valid.minutes>0)].copy()
    players=valid.groupby(K+['player_id'],as_index=False).agg(minutes=('minutes','sum'),points=('points','sum'),appearances=('game_id','nunique')).merge(prev,on=K+['player_id'],how='left',validate='one_to_one')
    rows=[]
    pg={k:x for k,x in players.groupby(K,sort=False)}
    for key,x in cur.groupby(K,sort=False):
        n=len(x);nvalid=int(x.valid.sum());cov=nvalid/n;a=dict(zip(K,key),roster_game_n=n,roster_valid_n=nvalid,roster_coverage=cov,roster_minute_closure=x.minute_valid.mean(),roster_point_closure=x.score_valid.mean(),roster_prior_minute_coverage=allprior.get((key[0]-1,key[1]),np.nan))
        if cov>=Q and nvalid>=10 and key in pg:
            v=pg[key].sort_values(['minutes','player_id'],ascending=[False,True]);m=v.minutes.to_numpy();pts=v.points.to_numpy();ms=m/m.sum();ps=pts/pts.sum();sc=np.sort(ps)[::-1];ppm=m/nvalid
            a.update(rot_effective=1/np.sum(ms**2),rot_top5_minutes=ms[:5].sum(),rot_top8_minutes=ms[:8].sum(),rot_n10=(ppm>=10).sum(),rot_n15=(ppm>=15).sum(),rot_scoring_effective=1/np.sum(ps**2),rot_star_share=sc[0],rot_top3_scoring=sc[:3].sum(),rot_star_gap=sc[0]-sc[1] if len(sc)>1 else np.nan,rot_bench_points_share=ps[5:].sum(),rot_second_scorer_ppg=np.sort(pts)[-2]/nvalid if len(pts)>1 else np.nan,rot_bench_ppg=pts[5:].sum()/nvalid)
            # Only when prior same-team minutes are sufficiently covered. This is production, not BPR.
            if a['roster_prior_minute_coverage']>=Q:
                ret=v.prior_minutes.notna().to_numpy();a.update(rot_return_min_share=ms[ret].sum(),rot_return_point_share=ps[ret].sum(),rot_return_top5_count=ret[:5].sum())
        rows.append(a)
    return pd.DataFrame(rows),cur

def screen(d,cols,out,phase4):
    b=phase4.b; e=phase4.E(d);e.cols+=cols;e.num=np.column_stack([e.num,d[cols].to_numpy(float)]);rows=[];co=[];inv=[]
    bases={'P03':tuple(phase4.COMPACT[2].split()),'P06':tuple(phase4.COMPACT[5].split())}
    groups={'consistency':['game_resid_sd','game_resid_q10'],'recent':['game_recent5_change','game_recent10_change'],'rotation':['rot_effective','rot_star_share'],'scoring':['rot_scoring_effective','rot_second_scorer_ppg'],'retention':['rot_return_min_share','rot_return_point_share']}
    for name,base in bases.items():
        inv.append((name,'reference',base,name,'full'))
        for c in cols:inv.append((name+'+'+c,'incremental',base+(c,),name,'full'))
        for group,cs in groups.items():
            if set(cs)<=set(cols):inv.append((name+'+'+group,'group',base+tuple(cs),name,'full'))
    for mode in ['loso','forward']:
        for tr,te in e.splits(tuple(YEARS),mode):
            for spec in inv:
                # skip no-training-value additions (don't silently impute all missing columns)
                added=[c for c in spec[2] if c in cols];train=d[d.season.isin(tr)]
                assert all(train[c].notna().any() for c in added), (spec, tr)
                e.record(tr,te,spec,.3,mode,rows,co)
        e.eval.cache_clear();e.pre.cache_clear()
    r=pd.DataFrame(rows);r.to_csv(out/'season_scores.csv',index=False)
    ref=r[r.category=='reference'][['validation','season','model','log_loss']].rename(columns={'model':'reference','log_loss':'reference_loss'})
    s=r.merge(ref,on=['validation','season','reference'],validate='many_to_one');s['delta']=s.log_loss-s.reference_loss
    summary=s.groupby(['validation','model','reference','category','features']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),brier=('brier','mean'),top5=('top5','sum'),delta=('delta','mean'),wins_vs_ref=('delta',lambda x:(x<-1e-10).sum())).reset_index().sort_values(['validation','log_loss']);summary.to_csv(out/'screen.csv',index=False)
    return summary

def sensitivity(d,out,p4):
    """Matched-window sensitivity and coefficient direction (exploratory)."""
    cols=['game_under10_share','game_recent10_change','rot_return_min_share','rot_return_point_share','rot_return_top5_count']
    e=p4.E(d);e.cols+=cols;e.num=np.column_stack([e.num,d[cols].to_numpy(float)]);rows=[];co=[]
    windows=[('full',tuple(YEARS),cols[:2]),('high_quality',tuple(y for y in YEARS if y not in [2005,2012,2013]),cols[:2]),('returners',tuple(y for y in YEARS if y>=2007),cols[2:])]
    for window,years,extra in windows:
        for mode in ['loso','forward']:
            for tr,te in e.splits(years,mode):
                for name,base in [('P03',tuple(p4.COMPACT[2].split())),('P06',tuple(p4.COMPACT[5].split()))]:
                    for c in ['']+extra:
                        fs=base+((c,) if c else ());id=name+('+'+c if c else '')
                        e.record(tr,te,(id,'compact',fs,name,window),.3,mode,rows,co)
            e.eval.cache_clear();e.pre.cache_clear()
    r=pd.DataFrame(rows);ref=r[r.model==r.reference][['window','validation','season','reference','log_loss']].rename(columns={'log_loss':'ref_loss'})
    r=r.merge(ref,on=['window','validation','season','reference'],validate='many_to_one');r['delta']=r.log_loss-r.ref_loss
    r.to_csv(out/'sensitivity_season_scores.csv',index=False)
    z=r.groupby(['window','validation','model']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),delta=('delta','mean'),wins_vs_ref=('delta',lambda x:(x<-1e-10).sum())).reset_index();z.to_csv(out/'sensitivity.csv',index=False)
    pd.DataFrame(co).to_csv(out/'sensitivity_coefficients.csv',index=False)
    print('Sensitivity checks:',z.round(4).to_string(index=False),sep='\n')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--games',type=Path,default=Path('crystal_ball/data/raw/phase5_team_games.csv'));p.add_argument('--roster-dir',type=Path,default=Path('data/raw'));p.add_argument('--phase4',type=Path,default=Path('crystal_ball/results/phase4/compact_leaderboard.csv'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase5_internal'));a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True)
    p4=load_module('phase4',Path(__file__).with_name('04_predictor_experiments.py'));b=p4.b;d=b.field_data(b.source_data(a.source),None)
    g=pd.read_csv(a.games);t=pd.read_csv(a.roster_dir/'roster_team_games.csv');p=pd.read_csv(a.roster_dir/'roster_player_games.csv');f=pd.read_csv(a.roster_dir/'roster_ncaa_filled.csv');assert not f.season.le(2021).any(), 'new supplemental development rows require identity audit'
    gf,g=game_features(g);rf,cur=roster_features(g,t,p);new=gf.merge(rf,on=K,validate='one_to_one');d=d.merge(new,on=K,how='left',validate='one_to_one');assert len(d)==1070 and d.game_n.notna().all() and d.roster_game_n.notna().all();assert (d.game_n==d.d1_games).all(), 'game counts differ from v3'
    # Stored ratings must agree with v3 for all tournament participants.
    ratings=g.groupby(K).team_adj_em.agg(['min','max']).reset_index();rr=d.merge(ratings,on=K,validate='one_to_one');np.testing.assert_allclose(rr.adj_em,rr['min'],atol=.00011);np.testing.assert_allclose(rr.adj_em,rr['max'],atol=.00011)
    cols=[c for c in new if c.startswith(('game_resid','game_downside','game_under','game_recent','game_top','rot_')) and not c.endswith('_n')];cols=[c for c in cols if c in d];assert not any(c in ['champion','rounds_won'] for c in cols)
    coverage=d.groupby('season')[cols].count().T;coverage.to_csv(out/'coverage_by_season.csv');cov=pd.DataFrame({'feature':cols,'available':[d[c].notna().sum() for c in cols],'champions_available':[d.loc[d.y==1,c].notna().sum() for c in cols]});cov.to_csv(out/'feature_coverage.csv',index=False)
    d[K+list(new.columns.difference(K))].to_csv(out/'development_features.csv',index=False);d.loc[d.y==1,['season','team']+cols].to_csv(out/'champion_profiles.csv',index=False)
    audit=d.groupby('season').agg(teams=('team_id','size'),game_coverage_mean=('game_coverage','mean'),game_quality_ok=('game_coverage',lambda s:(s>=Q).sum()),roster_coverage_mean=('roster_coverage','mean'),roster_quality_ok=('roster_coverage',lambda s:(s>=Q).sum()));audit.to_csv(out/'quality_by_season.csv')
    # Only screen features with >=80% availability and observed values in every development season. All fields retained; fold-local imputation.
    usable=[c for c in cols if d[c].notna().mean()>=.8 and (coverage.loc[c]>0).all()];s=screen(d,usable,out,p4)
    # Verify fixed P03/P06 against Phase 4 output when present.
    prior=a.phase4;replay=None
    if prior.exists():
        cmp=s[s.category=='reference'].merge(pd.read_csv(prior),on=['validation','model']);assert len(cmp)==4;replay=float((cmp.log_loss_x-cmp.log_loss_y).abs().max());assert replay<1e-4
    sensitivity(d,out,p4)
    for mode in ['loso','forward']:
        z=s[(s.validation==mode)&(s.category!='reference')].sort_values('delta').head(12).sort_values('delta',ascending=False);fig,ax=plt.subplots(figsize=(9,6));ax.barh(z.model,z.delta);ax.axvline(0);ax.set(xlabel='Log loss change vs matched fixed compact baseline',title=f'Internal feature screen — {mode}');fig.tight_layout();fig.savefig(out/f'screen_{mode}.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,4));audit[['game_coverage_mean','roster_coverage_mean']].plot(ax=ax,marker='o');ax.axhline(Q,linestyle='--');ax.set(ylabel='Mean valid game fraction (tournament teams)',ylim=(0,1.05),title='Historical data quality');fig.tight_layout();fig.savefig(out/'coverage.png',dpi=150);plt.close(fig)
    manifest=dict(source_sha256=hashfile(a.source),raw_sha256={str(path.name):hashfile(path) for path in [a.games]+[a.roster_dir/x for x in ['roster_team_games.csv','roster_player_games.csv','roster_ncaa_filled.csv']]},years=YEARS,rows=len(d),game_rows=len(g),games=g.game_id.nunique(),valid_game_rows=int(g.valid.sum()),same_date_rows=int(g.duplicated(K+['game_date'],False).sum()),scoring_valid_rows=int(flags(g.scoring_valid).sum()),features=cols,screened=usable,quality_threshold=Q,phase4_replay=replay,notes=['No reserved test outcomes used','No venue adjustment; residual uses Selection Sunday opponent and own ratings','Recent windows include entire tied date','Roster valid requires known periods, minutes within 5 of expected and exact points closure; valid games only','Prior-year returner identity from observed prior positive minutes; prior team minute coverage >=90%; 2020 allowed only as prior history','No external supplemental rows in development','Fixed C=.3 exploratory screen, fold-local median and standardization; no nested selection of additions','Sensitivity excludes 2005/2012/2013 as whole seasons and uses matched 2007+ returner window; same eight-season warmup'])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print(audit.round(3).to_string());print(cov.to_string(index=False));print(s.groupby('validation').head(12).round(4).to_string(index=False));print('Saved',out)
if __name__=='__main__':main()
