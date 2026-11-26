"""Development-only Phase 4. Run alongside 02_baseline_models.py from repo root."""
import os
for v in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[v]='1'
import argparse,hashlib,importlib.util,json,warnings
from pathlib import Path
from functools import lru_cache
import numpy as np,pandas as pd
from scipy.special import expit,log_expit,logsumexp
from sklearn.model_selection import GroupKFold
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
s=importlib.util.spec_from_file_location('phase2',Path(__file__).with_name('02_baseline_models.py'));b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
BASE={'A':('adj_em','log_seed'),'R':tuple(b.RAW_BASE)}; GRID=(.03,.3,3.); FIXED=.3
LOC='road_games road_wins road_win_pct neutral_games neutral_wins q1_games q1_wins'.split(); ROS='ret_same_min_pct transfer_min_pct newcomer_min_pct ret_prior_min_pct ret_same_pts_pct'.split(); EXP=['exp_prior_seasons']; WINDOWS={'full':2005,'location':2008,'roster':2007,'experience':2009}
GROUPS={'efficiency_split':'adj_o adj_d','shooting':'ft_pct three_pt_pct','turnovers':'adj_tov_pct adj_opp_tov_pct','rebounding':'adj_orb_pct adj_drb_pct','four_factors':'adj_efg_pct adj_opp_efg_pct adj_tov_pct adj_opp_tov_pct adj_orb_pct adj_drb_pct adj_ftr adj_opp_ftr','recent_form':'last10_wins last10_avg_margin','close_ot':'close5_games close5_wins ot_games ot_wins','resume':'wab_z sos_rank win_pct','style':'adj_tempo three_par opp_three_par','poll_shooting':'ap_poll_week6 ft_pct','location':'road_win_pct neutral_games neutral_wins','quad1':'q1_games q1_wins','continuity':'ret_same_min_pct transfer_min_pct ret_prior_min_pct ret_same_pts_pct','experience_continuity':'exp_prior_seasons ret_same_min_pct transfer_min_pct'}
COMPACT=['log_seed ap_poll_week6','log_seed ft_pct','log_seed ap_poll_week6 ft_pct','adj_em log_seed ap_poll_week6','adj_em log_seed ft_pct','adj_em log_seed ap_poll_week6 ft_pct','adj_em log_seed adj_tov_edge','adj_em log_seed adj_opp_tov_pct','adj_o adj_d log_seed','adj_em log_seed last10_wins','adj_em log_seed ap_poll_week6 ft_pct adj_tov_edge','adj_em wab_z sos_rank ap_poll_week6 ft_pct','log_seed ap_poll_week6 ft_pct adj_drb_pct adj_orb_pct','adj_em log_seed ap_poll_week6 ft_pct three_pt_pct','log_seed ap_poll_week6 ft_pct games_played','adj_em log_seed ap_poll_week6 ft_pct adj_opp_tov_pct adj_orb_pct adj_drb_pct','adj_em log_seed wab_z sos_rank','adj_em wab_z sos_rank log_seed ap_poll_week6 ft_pct','adj_o adj_d log_seed ap_poll_week6 ft_pct','adj_em log_seed ap_poll_week6 ft_pct last10_wins']
def inventory():
    rows=[]
    def add(id,cat,cols,ref='R',w=None):
        cols=tuple(dict.fromkeys(cols));w=w or ('experience' if set(cols)&set(EXP) else 'roster' if set(cols)&set(ROS) else 'location' if set(cols)&set(LOC) else 'full');rows.append((id,cat,cols,ref,w))
    for w in WINDOWS:
        for k,cols in BASE.items():add('BASE_'+k+'_'+w,'reference',cols,k,w)
    for c in b.BROAD+LOC+ROS+EXP:
        add('I_'+c,'individual',[c])
        for k,cols in BASE.items():
            if c not in cols:add('A_'+k+'_'+c,'incremental',cols+(c,),k)
    for n,cols in GROUPS.items():
        add('G_'+n,'group',cols.split());add('GA_'+n,'group',(['log_seed'] if n=='efficiency_split' else list(BASE['A']))+cols.split(),'A')
    for i,cols in enumerate(COMPACT,1):add(f'P{i:02}','compact',cols.split())
    return rows

def ridge(X,y,C):
    pen=np.r_[0.,np.full(X.shape[1]-1,1/C)];w=np.zeros(X.shape[1]);w[0]=np.log(y.mean()/(1-y.mean()))
    def obj(w):
        e=X@w;return np.logaddexp(0,e).sum()-y@e+.5*(pen*w)@w
    for _ in range(100):
        p=expit(X@w);g=X.T@(p-y)+pen*w
        if np.max(np.abs(g))<1e-7:return w
        step=np.linalg.solve((X.T*(p*(1-p)))@X+np.diag(pen),g);f=obj(w);t=1.
        while obj(w-t*step)>f-1e-4*t*(g@step)+1e-12:
            t*=.5
            if t<1e-9:raise RuntimeError('line search failed')
        w-=t*step
    if np.max(np.abs(X.T@(expit(X@w)-y)+pen*w))>1e-5:raise RuntimeError('ridge convergence failed')
    return w
class E:
    def __init__(self,d):
        self.d=d.reset_index(drop=True);self.y=d.y.to_numpy(float);self.year=d.season.to_numpy();self.cols=[c for c in b.BROAD+LOC+ROS+EXP if c!='conference']+['ap_ranked'];self.num=d[self.cols].to_numpy(float).copy();self.conf=d.conference.astype(str).to_numpy()
        for c in ROS+EXP:
            bad=~d.roster_quality.eq('ok')|b.flag(d.roster_lookback_censored).fillna(True)
            if c in EXP:bad=bad|b.flag(d.exp_censored).fillna(True)
            self.num[bad.to_numpy(bool),self.cols.index(c)]=np.nan
        for c in LOC:self.num[~d.location_quality.eq('ok').to_numpy(),self.cols.index(c)]=np.nan
    @lru_cache(maxsize=256)
    def splits(self,years,mode,inner=False):
        if mode=='loso' and inner:
            g=self.year[np.isin(self.year,years)];return [(tuple(sorted(set(g[a]))),tuple(sorted(set(g[z])))) for a,z in GroupKFold(n_splits=4).split(g,groups=g)]
        if mode=='loso':return [(tuple(x for x in years if x!=v),(v,)) for v in years]
        return [(tuple(x for x in years if x<v),(v,)) for v in (years[-3:] if inner else years[8:])]
    @lru_cache(maxsize=256)
    def pre(self,tr,te):
        a=np.flatnonzero(np.isin(self.year,tr));z=np.flatnonzero(np.isin(self.year,te));A=self.num[a].copy();Z=self.num[z].copy()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',RuntimeWarning);med=np.nanmedian(A,axis=0)
        med=np.nan_to_num(med,nan=0.);A=np.where(np.isfinite(A),A,med);Z=np.where(np.isfinite(Z),Z,med);mu=A.mean(0);sd=A.std(0);sd[sd<1e-12]=1.;cats=np.unique(self.conf[a]);return a,z,np.column_stack([np.ones(len(a)),(A-mu)/sd,self.conf[a,None]==cats]),np.column_stack([np.ones(len(z)),(Z-mu)/sd,self.conf[z,None]==cats]),cats
    @lru_cache(maxsize=80000)
    def eval(self,tr,te,cols,C):
        a,z,A,Z,cats=self.pre(tr,te);names=['intercept']+self.cols+['conference='+c for c in cats];ix=[0]
        for c in cols:
            if c=='conference':ix.extend(range(1+len(self.cols),len(names)))
            else:
                ix.append(names.index(c))
                if c=='ap_poll_week6':ix.append(names.index('ap_ranked'))
        ix=list(dict.fromkeys(ix));w=ridge(A[:,ix],self.y[a],C);l=log_expit(Z[:,ix]@w);lp=np.empty(len(z))
        for yr in te:
            m=self.year[z]==yr;lp[m]=l[m]-logsumexp(l[m])
        return float(-lp[self.y[z]==1].mean()),lp,tuple(names[i] for i in ix),w
    def score(self,tr,mode,cols,C):
        fs=self.splits(tr,mode,True);return np.average([self.eval(a,z,cols,C)[0] for a,z in fs],weights=[len(z) for a,z in fs])
    def record(self,tr,te,s,C,mode,rows,coefs,inner=np.nan,selected=None):
        id,cat,cols,ref,w=s;_,lp,names,v=self.eval(tr,te,cols,C);d=self.d[self.d.season.isin(te)];p=np.exp(lp);assert np.allclose(pd.Series(p).groupby(d.season.to_numpy()).sum(),1.)
        y=d.y.to_numpy();j=np.flatnonzero(y==1).item();tie=np.isclose(p,p[j],rtol=1e-10,atol=1e-14);lo=int(((p>p[j])&~tie).sum())+1;nt=int(tie.sum());credit=lambda k:float(np.clip((k-lo+1)/nt,0,1));rows.append(dict(season=te[0],champion=d.iloc[j].team,champion_probability=p[j],log_loss=-lp[j],brier=np.sum((p-y)**2),rank=lo+(nt-1)/2,top1=credit(1),top5=credit(5),top10=credit(10),model=id,category=cat,window=w,reference=ref,validation=mode,C=C,selected_model=selected or id,features=';'.join(cols),inner_loss=inner))
        if cat in ['compact','nested','reference','tuned_compact']:coefs.extend(dict(validation=mode,season=te[0],model=id,feature=n,coefficient=x,C=C,selected_model=selected or id) for n,x in zip(names,v))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--development',type=Path,default=Path('crystal_ball/data/modeling/development.parquet'));p.add_argument('--from-csv',action='store_true');p.add_argument('--phase2',type=Path,default=Path('crystal_ball/results/phase2'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase4'));args=p.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True);(out/'figures').mkdir(exist_ok=True)
    digest=hashlib.sha256(args.source.read_bytes()).hexdigest();raw=b.source_data(args.source);d=b.field_data(raw,None if args.from_csv else args.development)
    if not args.from_csv:
        expected=b.field_data(raw,None)
        for c in LOC+ROS+EXP:np.testing.assert_allclose(d[c].to_numpy(float),expected[c].to_numpy(float),equal_nan=True)
        for c in ['roster_quality','location_quality']:assert d[c].fillna('').equals(expected[c].fillna('')),c
        for c in ['exp_censored','roster_lookback_censored']:assert b.flag(d[c]).fillna(True).equals(b.flag(expected[c]).fillna(True)),c
    assert json.loads((args.phase2/'run_manifest.json').read_text())['source_sha256']==digest
    phase2=pd.read_csv(args.phase2/'season_scores.csv');specs=inventory();e=E(d);rows=[];coefs=[];choices=[]
    print(f'Development: {len(d)} teams; {len(b.YEARS)} seasons; {len(specs)} fixed specifications; SHA256 {digest}',flush=True)
    for w,start in WINDOWS.items():
        years=tuple(y for y in b.YEARS if y>=start);ss=[s for s in specs if s[4]==w];print(w,len(years),'seasons',len(ss),'specs',flush=True)
        for mode in ['loso','forward']:
            for tr,te in e.splits(years,mode):
                for s in ss:e.record(tr,te,s,FIXED,mode,rows,coefs)
                for k,cols in BASE.items():
                    vals=[e.score(tr,mode,cols,c) for c in GRID];j=int(np.argmin(vals));e.record(tr,te,('TUNED_'+k+'_'+w,'reference',cols,k,w),GRID[j],mode,rows,coefs,vals[j])
                if w=='full':
                    for id,cat,cols,ref,_ in ss:
                        if cat!='compact':continue
                        vals=[e.score(tr,mode,cols,c) for c in GRID];j=int(np.argmin(vals));e.record(tr,te,(id+'_tuned','tuned_compact',cols,ref,w),GRID[j],mode,rows,coefs,vals[j])
                    pool={}
                    for s in ss:
                        if s[1] in ['compact','reference']:pool.setdefault(tuple(sorted(s[2])),s)
                    cand=[(e.score(tr,mode,s[2],c),len(s[2]),c,s[0],s) for s in pool.values() for c in GRID];best=min(cand,key=lambda x:x[:4]);near=min((x for x in cand if x[0]<=best[0]+.05),key=lambda x:(x[1],x[2],x[0],x[3]))
                    for rule,(val,_,c,id,s) in [('all',best),('conservative',near)]:
                        e.record(tr,te,('NESTED_'+rule,'nested',s[2],'R',w),c,mode,rows,coefs,val,id);choices.append(dict(validation=mode,season=te[0],rule=rule,selected_model=id,features=';'.join(s[2]),C=c,inner_loss=val,inner_min=best[0],candidates=len(cand)))
                print(f'  {mode} {te[0]} done',flush=True)
            e.eval.cache_clear();e.pre.cache_clear()
    r=pd.DataFrame(rows);r.to_csv(out/'season_scores.csv',index=False);cf=pd.DataFrame(coefs);cf.to_csv(out/'fold_coefficients.csv',index=False);n=pd.DataFrame(choices);n.to_csv(out/'nested_choices.csv',index=False)
    ref=r[r.model.str.startswith(('BASE_','TUNED_'))][['validation','window','season','model','log_loss']].rename(columns={'model':'ref_model','log_loss':'reference_loss'});r['ref_model']=np.where(r.category.isin(['nested','tuned_compact'])|r.model.str.startswith('TUNED_'),'TUNED_','BASE_')+r.reference+'_'+r.window
    paired=r.merge(ref,on=['validation','window','season','ref_model'],validate='many_to_one');assert len(paired)==len(r);paired['delta']=paired.log_loss-paired.reference_loss;paired.to_csv(out/'paired_losses.csv',index=False);paired.loc[paired.category=='nested','features']='varies by fold'
    summary=paired.groupby(['validation','window','category','model','features']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),brier=('brier','mean'),top1=('top1','sum'),top5=('top5','sum'),top10=('top10','sum'),mean_rank=('rank','mean'),reference_loss=('reference_loss','mean'),delta=('delta','mean'),seasons_beating_reference=('delta',lambda x:(x<-1e-10).sum())).reset_index().sort_values(['validation','window','log_loss']);summary.to_csv(out/'predictor_experiments.csv',index=False)
    for cat in ['individual','incremental','group','compact','tuned_compact','nested']:summary[summary.category==cat].to_csv(out/f'{cat}_leaderboard.csv',index=False)
    check=r[r.model=='TUNED_R_full'].merge(phase2[phase2.model=='B12_ridge'][['validation','season','log_loss']],on=['validation','season'],suffixes=('','_phase2'),validate='one_to_one');assert len(check)==24;check['difference']=check.log_loss-check.log_loss_phase2;check.to_csv(out/'phase2_replay.csv',index=False);assert check.difference.abs().max()<1e-4,check.difference.abs().max()
    rng=np.random.default_rng(5600);boot=[]
    for (mode,id),g in paired[paired.category.isin(['compact','tuned_compact','nested'])].groupby(['validation','model']):
        a=g.delta.to_numpy();v=rng.choice(a,size=(5000,len(a)),replace=True).mean(1);boot.append(dict(validation=mode,model=id,delta=a.mean(),low=np.quantile(v,.025),high=np.quantile(v,.975),seasons=len(a)))
    pd.DataFrame(boot).to_csv(out/'paired_bootstrap_descriptive.csv',index=False)
    di=[];years=tuple(b.YEARS)
    for id,cat,cols,ref,w in specs:
        if cat!='compact':continue
        _,_,names,v=e.eval(years,years,cols,FIXED);_,_,A,_,cats=e.pre(years,years);allnames=['intercept']+e.cols+['conference='+c for c in cats];X=A[:,[allnames.index(n) for n in names[1:]]]
        for j,(name,x) in enumerate(zip(names[1:],v[1:])):
            other=np.delete(X,j,axis=1);res=X[:,j]-other@np.linalg.lstsq(other,X[:,j],rcond=None)[0] if other.shape[1] else X[:,j];vif=np.inf if res@res<1e-12 else (X[:,j]@X[:,j])/(res@res);di.append(dict(model=id,feature=name,coefficient=x,odds_multiplier=np.exp(x),vif=vif,C=FIXED))
    pd.DataFrame(di).to_csv(out/'compact_diagnostics.csv',index=False);cf[cf.model.str.startswith('P')].groupby(['validation','model','feature']).coefficient.agg(['mean','std','min','max']).reset_index().to_csv(out/'coefficient_stability.csv',index=False)
    pd.DataFrame([(id,cat,';'.join(cols),ref,w) for id,cat,cols,ref,w in specs],columns=['model','category','features','reference','window']).to_csv(out/'experiment_inventory.csv',index=False)
    full=summary[summary.window=='full'];pivot=full[full.category.isin(['compact','tuned_compact','nested'])|full.model.eq('TUNED_R_full')].pivot(index='model',columns='validation',values='log_loss');ax=pivot.sort_values('forward').head(12).sort_values('forward',ascending=False).plot.barh(figsize=(9,6));ax.set(xlabel='Championship log loss',title='Compact models: two validation designs');ax.figure.tight_layout();ax.figure.savefig(out/'figures/01_compact_comparison.png',dpi=160);plt.close(ax.figure)
    for mode in ['loso','forward']:
        top=full[(full.validation==mode)&(full.category=='incremental')].sort_values('delta').head(15).sort_values('delta',ascending=False);fig,ax=plt.subplots(figsize=(9,6));ax.barh(top.model,top.delta);ax.axvline(0,linewidth=1);ax.set(xlabel='Log-loss difference vs matched fixed baseline',title=f'Top incremental tests — {mode}');fig.tight_layout();fig.savefig(out/f'figures/02_incremental_{mode}.png',dpi=160);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4))
    for (mode,rule),g in n.groupby(['validation','rule']):ax.plot(g.season,g.features.str.split(';').str.len(),marker='o',label=f'{mode} / {rule}')
    ax.set(ylabel='Selected predictor columns',xlabel='Held-out season',title='Nested selection complexity');ax.legend();fig.tight_layout();fig.savefig(out/'figures/03_nested_complexity.png',dpi=160);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4))
    for id in ['TUNED_R_full','P03_tuned','P06_tuned','NESTED_all','NESTED_conservative']:
        g=r[(r.model==id)&(r.validation=='forward')].sort_values('season');ax.plot(g.season,g.log_loss,marker='o',label=id)
    ax.set(ylabel='Champion log loss',xlabel='Held-out season',title='Chronological model failures');ax.legend(fontsize=8);fig.tight_layout();fig.savefig(out/'figures/04_forward_seasons.png',dpi=160);plt.close(fig)
    (out/'run_manifest.json').write_text(json.dumps(dict(source_sha256=digest,years=b.YEARS,rows=len(d),fixed_C=FIXED,tuning_grid=GRID,fixed_specs=len(specs),phase2_max_abs_diff=float(check.difference.abs().max()),windows=WINDOWS,notes=['Development outcomes only','Fixed ridge screens; separate nested compact and joint selection','Roster/location invalid values masked and training median imputed; full fields retained','Restricted windows have matched baselines and eight-season warmup','AP missing=26 plus ranked indicator','Nested pool restricted to 20 compact hypotheses and two references; EDA-informed hypotheses not untouched validation','Bootstrap descriptive only, no adjustment for selection or overlapping training']),indent=2)+'\n')
    print('Phase 2 B12 max season loss difference:',check.difference.abs().max(),flush=True);print(full.groupby('validation').head(12).round(4).to_string(index=False),flush=True);print('Saved',out,flush=True)
if __name__=='__main__':main()
