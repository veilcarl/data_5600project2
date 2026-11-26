"""NCAA Crystal Ball Phase 2. Run from repository root.
Default: reads Phase 1 development.parquet and raw v3 for milestone replay.
Override --source and --development (CSV supported for independent verification).
No 2022–2026 outcomes are used for fitting, tuning or scoring.
"""
import os
for v in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[v]='1'
import argparse, json, hashlib, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import scipy
from scipy.optimize import minimize
from scipy.special import logsumexp, log_expit
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.exceptions import ConvergenceWarning
import statsmodels.api as sm
warnings.filterwarnings("ignore", message="Setting penalty=None.*")

YEARS=[y for y in range(2005,2022) if y!=2020]
BASE=['adj_em','wab_z','sos_z']
RAW_BASE=['adj_em','wab_z','sos_rank']
# Explicit full-history allowlist: 52 complete candidate columns plus AP rank.
BROAD='conference tournament_seed games_played wins losses win_pct adj_o adj_d adj_em adj_tempo rank_adj_o rank_adj_d rank_adj_em adj_efg_pct adj_opp_efg_pct adj_efg_margin adj_tov_pct adj_opp_tov_pct adj_tov_edge adj_orb_pct adj_drb_pct adj_reb_edge adj_ftr adj_opp_ftr adj_ftr_margin ffi_adj wab sos_rank ap_poll_week6 total_fg3m total_fg3a three_pt_pct total_ftm total_fta ft_pct wab_z d1_games d1_wins d1_losses fga fg3a three_par opp_fga opp_fg3a opp_three_par last10_wins last10_avg_margin close5_games close5_wins ot_games ot_wins sos_z log_seed'.split()
SPEC=[('B01',['log_seed']),('B02',['adj_em']),('B03',['adj_em','log_seed']),('B04',['adj_em','wab_z']),('B05',['adj_em','sos_z']),('B06',BASE),('B07',BASE+['log_seed']),('B06raw',RAW_BASE)]
C_GRID=[.003,.03,.3,3.,30.]
# Fixed grids, predeclared; advanced feature selection later.
TUNED=[('B08','ridge',BROAD,C_GRID),('B09','lasso',BROAD,C_GRID),('B10','elastic',BROAD,[(c,r) for c in C_GRID for r in [.25,.5,.75]]),('B11','pca',BROAD,[(k,c) for k in [2,3,5,8,12,16,20,30] for c in [.3,3.]]),('B12','ridge',RAW_BASE,[.03,.3,3.])]

def flag(s):
    vals=s.astype(str).str.lower().map({'true':True,'false':False,'1':True,'0':False,'t':True,'f':False})
    if vals[s.notna()].isna().any(): raise ValueError('Unexpected flag values')
    return vals

def source_data(path):
    d=pd.read_csv(path,low_memory=False)
    d=d[d.season.isin(YEARS)].copy()
    d=d[~flag(d.is_reclassifying).astype(bool)].copy()
    d['y']=flag(d.champion).eq(True).astype(int)
    d['sos_z']=d.groupby('season').sos_rank.transform(lambda x:(x-x.mean())/x.std(ddof=1))
    d['log_seed']=np.log(d.tournament_seed)
    return d.sort_values(['season','team_id']).reset_index(drop=True)

def field_data(raw, path):
    expected=raw[flag(raw.made_tournament).eq(True)].copy().reset_index(drop=True)
    if path is None: d=expected.copy()
    else:
        if path.suffix=='.parquet':
            import polars as pl
            d=pd.DataFrame(pl.read_parquet(path).to_dicts())
        else: d=pd.read_csv(path,low_memory=False)
        d=d.sort_values(['season','team_id']).reset_index(drop=True)
        d['y']=flag(d.champion).eq(True).astype(int)
        assert d[['season','team_id','y']].equals(expected[['season','team_id','y']]), 'Phase 1 keys or labels differ from source'
        for c in BROAD:
            if c=='conference': assert d[c].equals(expected[c]),c
            else: np.testing.assert_allclose(d[c].to_numpy(float),expected[c].to_numpy(float),rtol=1e-9,atol=1e-10,equal_nan=True,err_msg=c)
    assert len(d)==1070 and d.season.unique().tolist()==YEARS
    assert (d.groupby('season').y.sum()==1).all()
    assert not d.duplicated(['season','team_id']).any()
    assert d[BROAD].drop(columns='ap_poll_week6').notna().all().all()
    # AP null explicitly means unranked; use rank 26 and separate ranked indicator.
    d['ap_ranked']=d.ap_poll_week6.notna().astype(float)
    d['ap_poll_week6']=d.ap_poll_week6.fillna(26.)
    return d

def group_indices(d):
    return list(d.groupby('season',sort=True).indices.values())

def normalize(d, logits, mode):
    out=np.empty(len(d)); logs=np.empty(len(d)); scores=log_expit(logits) if mode=='sigmoid' else logits
    for ix in group_indices(d):
        logs[ix]=scores[ix]-logsumexp(scores[ix]);out[ix]=np.exp(logs[ix])
    return out,logs

def metrics(d,p,lp):
    rows=[]
    for y,ix in d.groupby('season',sort=True).indices.items():
        g=d.iloc[ix]; a=g.y.to_numpy(); j=np.flatnonzero(a==1).item(); q=p[ix];
        # Ties receive fractional top-k credit; rank is average tied rank.
        tied=np.isclose(q,q[j],rtol=1e-10,atol=1e-14); greater=(q>q[j])&~tied
        lo=int(greater.sum())+1; n=int(tied.sum()); rank=lo+(n-1)/2
        credit=lambda k: float(np.clip((k-lo+1)/n,0,1))
        rows.append(dict(season=y,champion=g.iloc[j].team,champion_probability=q[j],log_loss=-lp[ix[j]],brier=np.sum((q-a)**2),rank=rank,top1=credit(1),top5=credit(5),top10=credit(10)))
    return pd.DataFrame(rows)

def make_pre(cols):
    num=[c for c in cols if c!='conference']
    if 'ap_poll_week6' in num: num=num+['ap_ranked']
    tr=[('num',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler())]),num)]
    if 'conference' in cols: tr.append(('conf',OneHotEncoder(handle_unknown='ignore',sparse_output=False),['conference']))
    return ColumnTransformer(tr)

def model(kind,cols,h):
    steps=[('pre',make_pre(cols))]
    if kind=='pca':
        k,c=h; steps.append(('pca',PCA(n_components=k,svd_solver='full'))); lr=LogisticRegression(C=c,max_iter=5000,tol=1e-7,solver='lbfgs')
    elif kind=='logit': lr=LogisticRegression(C=np.inf,max_iter=5000,tol=1e-8,solver='lbfgs')
    elif kind=='ridge': lr=LogisticRegression(C=h,max_iter=5000,tol=1e-7,solver='lbfgs')
    elif kind=='lasso': lr=LogisticRegression(C=h,penalty='l1',solver='liblinear',max_iter=5000,tol=1e-6,random_state=42)
    else:
        c,r=h; lr=LogisticRegression(C=c,penalty='elasticnet',l1_ratio=r,solver='saga',max_iter=20000,tol=1e-4,random_state=42)
    steps.append(('model',lr));return Pipeline(steps)

def conditional(tr,te,cols):
    scaler=StandardScaler().fit(tr[cols]); X=scaler.transform(tr[cols]); Z=scaler.transform(te[cols]); a=tr.y.to_numpy(); groups=group_indices(tr)
    def obj(b):
        eta=X@b; loss=0.;grad=np.zeros(len(b))
        for ix in groups:
            e=eta[ix]; l=logsumexp(e); p=np.exp(e-l); loss+=l-e@a[ix];grad+=X[ix].T@(p-a[ix])
        return loss,grad
    m=minimize(obj,np.zeros(X.shape[1]),jac=True,method='BFGS',options={'gtol':1e-8,'maxiter':1000})
    if not np.isfinite(m.x).all() or np.max(np.abs(obj(m.x)[1]))>1e-5: raise RuntimeError(f'Conditional convergence: {m.message}')
    H=np.zeros((len(cols),len(cols)))
    for ix in groups:
        x=X[ix]; e=x@m.x;p=np.exp(e-logsumexp(e));u=p@x;H+=x.T@(p[:,None]*x)-np.outer(u,u)
    return Z@m.x,(m.x,np.sqrt(np.diag(np.linalg.inv(H))))

def sparse_fit(X,y,Z,h,kind):
    # Exact convex L1/elastic-net objective, split coefficients into positive
    # and negative parts; intercept is not penalized.
    c,r=(h,1.) if kind=='lasso' else h
    n=X.shape[1]; a=1/c
    def obj(v):
        w=v[1:n+1]-v[n+1:]; eta=v[0]+X@w
        residual=np.exp(log_expit(eta))-y
        g=X.T@residual+a*(1-r)*w
        f=np.logaddexp(0,eta).sum()-eta@y+a*(r*v[1:].sum()+.5*(1-r)*(w@w))
        return f,np.r_[residual.sum(),g+a*r,-g+a*r]
    init=np.zeros(2*n+1); init[0]=np.log(y.mean()/(1-y.mean()))
    res=minimize(obj,init,jac=True,method='L-BFGS-B',bounds=[(None,None)]+[(0,None)]*(2*n),options={'maxiter':3000,'ftol':1e-10,'gtol':1e-6})
    if not res.success: raise RuntimeError(f'{kind} optimization: {res.message}')
    return res.x[0]+Z@(res.x[1:n+1]-res.x[n+1:])

def fit_predict(tr,te,kind,cols,h):
    if kind=='conditional': return conditional(tr,te,cols)[0]
    if kind in ('lasso','elastic'):
        pre=make_pre(cols).fit(tr);return sparse_fit(pre.transform(tr),tr.y.to_numpy(),pre.transform(te),h,kind)
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',category=FutureWarning)
        warnings.filterwarnings('ignore',message='Setting penalty=None.*')
        warnings.filterwarnings('error',category=ConvergenceWarning)
        m=model(kind,cols,h).fit(tr,tr.y)
    return m.decision_function(te)

def folds(d,mode,inner=False):
    years=sorted(d.season.unique())
    if mode=='loso':
        if inner:
            for a,b in GroupKFold(n_splits=4).split(d,groups=d.season): yield d.iloc[a],d.iloc[b]
        else:
            for y in years: yield d[d.season!=y],d[d.season==y]
    else:
        # Chronological inner folds: last 3 training seasons, each fit on earlier seasons.
        for y in (years[-3:] if inner else years[8:]): yield d[d.season<y],d[d.season==y]

def tune(tr,kind,cols,grid,mode):
    fs=[]
    for a,b in folds(tr,mode,True):
        pre=make_pre(cols).fit(a);X=pre.transform(a);Z=pre.transform(b)
        if kind=='pca':
            pc=PCA(n_components=max(k for k,c in grid),svd_solver='full').fit(X);X=pc.transform(X);Z=pc.transform(Z)
        fs.append((X,a.y.to_numpy(),Z,b,group_indices(b)))
    scores=[]
    for h in grid:
        losses=[]
        for X,y,Z,b,groups in fs:
            if kind in ('lasso','elastic'): eta=sparse_fit(X,y,Z,h,kind)
            else:
                k,c=h if kind=='pca' else (X.shape[1],h)
                m=LogisticRegression(C=c,max_iter=5000,tol=1e-7,solver='lbfgs')
                with warnings.catch_warnings():
                    warnings.filterwarnings('error',category=ConvergenceWarning);m.fit(X[:,:k],y)
                eta=m.decision_function(Z[:,:k])
            l=log_expit(eta);yy=b.y.to_numpy()
            for ix in groups: losses.append(logsumexp(l[ix])-l[ix][yy[ix]==1].item())
        scores.append(np.mean(losses))
    return grid[int(np.argmin(scores))]

def record(tr,te,id,kind,cols,h,mode,rows,preds):
    eta=np.zeros(len(te)) if kind=='uniform' else fit_predict(tr,te,kind,cols,h)
    p,lp=normalize(te,eta,'softmax' if kind in ('conditional','uniform') else 'sigmoid')
    assert np.allclose(pd.Series(p).groupby(te.season.to_numpy()).sum(),1)
    z=metrics(te,p,lp); z['model']=id;z['validation']=mode;z['hyperparameter']=json.dumps(h);rows.append(z)
    q=te[['season','team_id','team','y']].copy();q['probability']=p;q['log_probability']=lp;q['model']=id;q['validation']=mode;preds.append(q)

def milestone_replay(raw):
    d=raw[raw.season>=2009].copy().reset_index(drop=True); result=[]
    def build(h):
        return Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler()),('model',LogisticRegression(C=h,max_iter=2000,solver='lbfgs'))])
    def loss(a,b):
        q=np.clip(b,1e-8,1);g=a[['season','y']].assign(q=q);p=g.q/g.groupby('season').q.transform('sum');return -np.log(p[g.y==1]).mean()
    def tune_old(t,grid):
        vals=[]
        for h in grid:
            o=np.empty(len(t))
            for a,b in GroupKFold(n_splits=4).split(t,groups=t.season):
                m=build(h).fit(t.iloc[a][RAW_BASE],t.iloc[a].y);o[b]=m.predict_proba(t.iloc[b][RAW_BASE])[:,1]
            vals.append(loss(t,o))
        return grid[int(np.argmin(vals))]
    for name,grid in [('M21 regularized',[.03,.3,3.]),('M21 unpenalized',[np.inf])]:
        o=np.empty(len(d))
        for a,b in GroupKFold(n_splits=5).split(d,groups=d.season):
            t=d.iloc[a].reset_index(drop=True);h=tune_old(t,grid);m=build(h).fit(t[RAW_BASE],t.y);o[b]=m.predict_proba(d.iloc[b][RAW_BASE])[:,1]
        rank=pd.Series(o).groupby(d.season).rank(ascending=False,method='min');result.append(dict(model=name,rows=len(d),seasons=d.season.nunique(),log_loss=loss(d,o),top5=int((rank[d.y==1]<=5).sum())))
    return pd.DataFrame(result)

def diagnostics(d):
    rows=[]
    for id,cols in SPEC:
        b,se=conditional(d,d,cols)[1]
        for c,v,s in zip(cols,b,se): rows.append(dict(model=id+'_conditional',feature=c,coef=v,se=s,odds_ratio=np.exp(v),ci_low=np.exp(v-1.96*s),ci_high=np.exp(v+1.96*s)))
        X=StandardScaler().fit_transform(d[cols]); m=sm.Logit(d.y.to_numpy(),sm.add_constant(X)).fit(disp=False,maxiter=200)
        if not m.mle_retvals['converged']: raise RuntimeError('Statsmodels failed: '+id)
        for c,v,s in zip(['intercept']+cols,m.params,m.bse): rows.append(dict(model=id+'_logit',feature=c,coef=v,se=s,odds_ratio=np.exp(v),ci_low=np.exp(v-1.96*s),ci_high=np.exp(v+1.96*s)))
    return pd.DataFrame(rows)

def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));a.add_argument('--development',type=Path,default=None);a.add_argument('--from-csv',action='store_true');a.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase2'));args=a.parse_args()
    path=None if args.from_csv else (args.development or Path('crystal_ball/data/modeling/development.parquet'))
    raw=source_data(args.source);d=field_data(raw,path);args.out.mkdir(parents=True,exist_ok=True)
    print('Source SHA256:',hashlib.sha256(args.source.read_bytes()).hexdigest(),flush=True);print('Development:',len(d),'rows;',len(YEARS),'seasons;',len(BROAD),'broad candidate columns',flush=True)
    print('Replaying Milestone 21...',flush=True);old=milestone_replay(raw);old.to_csv(args.out/'milestone21_replay.csv',index=False);print(old.to_string(index=False),flush=True)
    rows=[];preds=[]
    for mode in ['loso','forward']:
        fs=list(folds(d,mode)); print('Validation:',mode,flush=True)
        for a,b in fs: record(a,b,'B00_uniform','uniform',[],None,mode,rows,preds)
        for id,cols in SPEC:
            for kind in ['logit','conditional']:
                for a,b in fs: record(a,b,id+'_'+kind,kind,cols,None,mode,rows,preds)
        for id,kind,cols,grid in TUNED:
            print('  tuning',id,kind,flush=True)
            for a,b in fs:
                h=tune(a,kind,cols,grid,mode);record(a,b,id+'_'+kind,kind,cols,h,mode,rows,preds)
            pd.concat(rows,ignore_index=True).to_csv(args.out/'checkpoint_season_scores.csv',index=False)
    r=pd.concat(rows,ignore_index=True);p=pd.concat(preds,ignore_index=True)
    summary=r.groupby(['validation','model']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),brier=('brier','mean'),top1=('top1','sum'),top5=('top5','sum'),top10=('top10','sum'),mean_rank=('rank','mean'),median_rank=('rank','median')).reset_index().sort_values(['validation','log_loss'])
    ref=r[r.model=='B02_conditional'][['validation','season','log_loss']].rename(columns={'log_loss':'reference_loss'}); paired=r.merge(ref,on=['validation','season']);paired['delta_vs_adjem']=paired.log_loss-paired.reference_loss
    summary.to_csv(args.out/'baseline_model_results.csv',index=False);r.to_csv(args.out/'season_scores.csv',index=False);p.to_csv(args.out/'season_predictions.csv',index=False);paired.to_csv(args.out/'paired_losses.csv',index=False);diagnostics(d).to_csv(args.out/'coefficient_diagnostics.csv',index=False)
    (args.out/'run_manifest.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(args.source.read_bytes()).hexdigest(),years=YEARS,broad=BROAD,sklearn=sklearn.__version__,numpy=np.__version__,scipy=scipy.__version__,pandas=pd.__version__,tuning={id:grid for id,kind,cols,grid in TUNED}),indent=2)+'\n')
    print(summary.round(4).to_string(index=False));print('Saved',args.out)
if __name__=='__main__': main()
