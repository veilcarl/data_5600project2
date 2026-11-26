"""Phase 3: development-only EDA. Run from repository root."""
import os
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']: os.environ[k]='1'
import argparse, hashlib, importlib.util, json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import spearmanr, rankdata
from sklearn.linear_model import LinearRegression
YEARS=[y for y in range(2005,2022) if y!=2020]
ROSTER='ret_same_min_pct transfer_min_pct newcomer_min_pct ret_prior_min_pct ret_same_pts_pct exp_prior_seasons'.split()
LOCATION='road_games road_wins road_win_pct neutral_games neutral_wins q1_games q1_wins'.split()
CORE='adj_em adj_o adj_d tournament_seed wab_z sos_rank last10_wins last10_avg_margin three_pt_pct three_par ft_pct adj_tempo ret_same_min_pct exp_prior_seasons'.split()
def rho(s,c):
    return spearmanr(s[c],s.rounds_won).statistic if s[c].nunique()>1 and s.rounds_won.nunique()>1 else np.nan
def partial(s,c):
    x=rankdata(s[c]);y=rankdata(s.rounds_won)
    z=np.column_stack([pd.get_dummies(s.season.astype(str),drop_first=True,dtype=float),rankdata(s.tournament_seed),rankdata(s.adj_em)])
    x=x-LinearRegression().fit(z,x).predict(z);y=y-LinearRegression().fit(z,y).predict(z)
    return np.corrcoef(x,y)[0,1] if np.std(x)>1e-8 and np.std(y)>1e-8 else np.nan
def sample(d,c):
    s=d[d[c].notna()]
    if c in ROSTER:s=s[s.season.ge(2009 if c=='exp_prior_seasons' else 2007)&s.roster_quality.eq('ok')]
    if c in LOCATION:s=s[s.location_quality.eq('ok')]
    return s

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--development',type=Path,default=Path('crystal_ball/data/modeling/development.parquet'));p.add_argument('--inventory',type=Path,default=Path('crystal_ball/results/phase1/predictor_inventory.csv'));p.add_argument('--phase2',type=Path,default=Path('crystal_ball/results/phase2'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase3'));p.add_argument('--from-csv',action='store_true');a=p.parse_args()
    out=a.out;figs=out/'figures';figs.mkdir(parents=True,exist_ok=True)
    def csv(x,n):x.to_csv(out/f'{n}.csv',index=False)
    def save(fig,n):fig.tight_layout();fig.savefig(figs/f'{n}.png',dpi=160,bbox_inches='tight');plt.close(fig)
    spec=importlib.util.spec_from_file_location('phase2',Path(__file__).with_name('02_baseline_models.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    raw=m.source_data(a.source);d=raw[m.flag(raw.made_tournament).eq(True)].copy().reset_index(drop=True);pd2=m.field_data(raw,None if a.from_csv else a.development)
    if not a.from_csv:
        import polars as pl
        v=pd.DataFrame(pl.read_parquet(a.development).to_dicts()).sort_values(['season','team_id']).reset_index(drop=True)
        for c in ROSTER+LOCATION+['rounds_won']:np.testing.assert_allclose(v[c].to_numpy(float),d[c].to_numpy(float),equal_nan=True,rtol=1e-9,atol=1e-10)
        for c in ['roster_quality','location_quality']:assert v[c].equals(d[c]),c
    assert len(d)==1070 and sorted(d.season.unique())==YEARS and d.groupby('season').y.sum().eq(1).all()
    d['ap_ranked']=d.ap_poll_week6.notna().astype(int);d['ap_rank_encoded']=d.ap_poll_week6.fillna(26)
    inv=pd.read_csv(a.inventory);cand=inv.loc[inv.role.eq('candidate'),'column'].tolist();assert len(cand)==66
    num=[c for c in cand if c not in ['conference','ap_poll_week6']]+['ap_ranked','ap_rank_encoded']
    champs=d[d.y.eq(1)];csv(champs[['season','team','roster_quality']+CORE],'champion_profiles')
    stages=d.groupby('rounds_won').agg(teams=('y','size'),**{c:(c,'median') for c in CORE}).reset_index();csv(stages,'stage_profiles')
    screen=[];profiles=[]
    for c in num:
        s=sample(d,c);pc=partial(s,c) if c not in ['tournament_seed','log_seed','adj_em','rank_adj_em'] else np.nan
        screen.append(dict(feature=c,n=len(s),seasons=s.season.nunique(),champions=int(s.y.sum()),spearman_rounds=rho(s,c),partial_rank_seed_adjem_year=pc))
        for k in range(7):
            z=s.loc[s.rounds_won.ge(k),c];profiles.append(dict(feature=c,min_round_wins=k,n=len(z),median=z.median(),q25=z.quantile(.25),q75=z.quantile(.75),mean=z.mean()))
    screen=pd.DataFrame(screen);csv(screen,'predictor_screen');csv(pd.DataFrame(profiles),'cumulative_profiles')
    d['expected_wins']=np.nan
    for y in YEARS:
        ix=d.season.eq(y);d.loc[ix,'expected_wins']=d.loc[ix,'tournament_seed'].map(d.loc[~ix].groupby('tournament_seed').rounds_won.mean())
    d['wins_above_seed']=d.rounds_won-d.expected_wins
    seed=d.groupby('tournament_seed').agg(teams=('y','size'),champions=('y','sum'),mean_wins=('rounds_won','mean'),sweet16=('made_s16',lambda x:m.flag(x).mean()),final4=('made_f4',lambda x:m.flag(x).mean())).reset_index();csv(seed,'seed_results')
    csv(d[['season','team','team_id','tournament_seed','rounds_won','expected_wins','wins_above_seed','adj_em','wab_z']].sort_values('wins_above_seed',ascending=False),'seed_overperformance')
    corr=d[num].corr(method='spearman');corr.to_csv(out/'spearman_correlation.csv');available=d[num].notna().astype(int);(available.T@available).to_csv(out/'correlation_pair_counts.csv')
    pairs=pd.DataFrame([dict(feature_a=c,feature_b=b,rho=corr.loc[c,b],n=int((d[c].notna()&d[b].notna()).sum())) for i,c in enumerate(num) for b in num[i+1:] if abs(corr.loc[c,b])>=.90]);csv(pairs,'high_correlation_pairs')
    era=[];d['era']=np.where(d.season<=2012,'2005–2012','2013–2021')
    for label,s in d.groupby('era'):
        for c in CORE[:12]:era.append(dict(era=label,feature=c,teams=len(s),field_median=s[c].median(),champion_median=s.loc[s.y.eq(1),c].median(),spearman_rounds=rho(s,c)))
    csv(pd.DataFrame(era),'era_profiles')
    rq=[]
    for c in ROSTER:
        t=d[d.season.ge(2009 if c=='exp_prior_seasons' else 2007)&d[c].notna()]
        for name,s in [('all_available',t),('ok_only',t[t.roster_quality.eq('ok')]),('exclude_2012_2013',t[~t.season.isin([2012,2013])])]:rq.append(dict(feature=c,sample=name,n=len(s),champions=int(s.y.sum()),seasons=s.season.nunique(),spearman_rounds=rho(s,c),partial_rank_seed_adjem_year=partial(s,c)))
    csv(pd.DataFrame(rq),'roster_sensitivity')
    # Additional descriptive summaries; use recorded seed labels and AP week 6.
    csv(d.groupby('conference').agg(teams=('y','size'),champions=('y','sum'),mean_wins=('rounds_won','mean')).reset_index().sort_values('champions',ascending=False),'conference_profiles')
    csv(d.groupby('ap_ranked').agg(teams=('y','size'),champions=('y','sum'),mean_wins=('rounds_won','mean')).reset_index(),'ap_poll_profiles')
    csv(d.groupby('y')[['ft_pct','three_pt_pct','last10_wins','last10_avg_margin']].median().reset_index(),'shooting_form_medians')
    dependencies=pd.DataFrame([{'relationship':'AdjEM = AdjO - AdjD','max_abs_error':(d.adj_em-d.adj_o+d.adj_d).abs().max()},{'relationship':'Roster minutes shares sum to 1','max_abs_error':(d.ret_same_min_pct+d.transfer_min_pct+d.newcomer_min_pct-1).abs().max()},{'relationship':'total_fg3a = fg3a','max_abs_error':(d.total_fg3a-d.fg3a).abs().max()},{'relationship':'losses = d1_losses','max_abs_error':(d.losses-d.d1_losses).abs().max()}]);csv(dependencies,'linear_dependencies')
    hsh=hashlib.sha256(a.source.read_bytes()).hexdigest();manifest=json.loads((a.phase2/'run_manifest.json').read_text());assert manifest['source_sha256']==hsh and manifest['years']==YEARS and manifest['broad']==m.BROAD
    scores=pd.read_csv(a.phase2/'season_scores.csv');pred=pd.read_csv(a.phase2/'season_predictions.csv');assert set(scores.season)<=set(YEARS) and set(pred.season)<=set(YEARS)
    fail=scores[scores.model.isin(['B12_ridge','B03_conditional','B09_lasso','B04_logit'])];csv(fail,'baseline_failures')
    coef=[];diff=0.
    for mode in ['loso','forward']:
        for train,test in m.folds(pd2,mode):
            year=int(test.season.iloc[0]);h=float(scores.loc[(scores.model=='B09_lasso')&(scores.validation==mode)&(scores.season==year),'hyperparameter'].item());pre=m.make_pre(m.BROAD).fit(train);X=pre.transform(train);Z=pre.transform(test);k=X.shape[1]
            eta=m.sparse_fit(X,train.y.to_numpy(),np.vstack([np.zeros((1,k)),np.eye(k),Z]),h,'lasso');w=eta[1:k+1]-eta[0]
            pp,_=m.normalize(test,eta[k+1:],'sigmoid');old=pred[(pred.model=='B09_lasso')&(pred.validation==mode)&(pred.season==year)].set_index('team_id').loc[test.team_id,'probability'].to_numpy();diff=max(diff,float(np.max(np.abs(pp-old))))
            for name,b in zip(pre.get_feature_names_out(),w):coef.append(dict(validation=mode,season=year,C=h,feature=name,coefficient=b,selected=abs(b)>1e-6))
    assert diff<1e-3, f'LASSO replay mismatch {diff}'
    coef=pd.DataFrame(coef);csv(coef,'lasso_fold_coefficients');st=coef.groupby(['validation','feature']).agg(folds_present=('selected','size'),selected_folds=('selected','sum'),mean_coefficient=('coefficient','mean')).reset_index();st['total_folds']=st.validation.map({'loso':16,'forward':8});st['selection_rate']=st.selected_folds/st.total_folds;csv(st.sort_values(['validation','selection_rate'],ascending=[True,False]),'lasso_stability')
    fig,ax=plt.subplots(figsize=(9,4));ax.bar(seed.tournament_seed,seed.mean_wins);ax.set(xticks=range(1,17),xlabel='Tournament seed',ylabel='Mean main-bracket wins',title='Seed and tournament advancement');save(fig,'01_seed_advancement')
    fig,axs=plt.subplots(2,3,figsize=(12,7))
    for ax,c in zip(axs.flat,['adj_em','adj_o','adj_d','wab_z','last10_avg_margin','three_par']):ax.boxplot([d.loc[d.rounds_won.eq(k),c].dropna() for k in range(7)],showfliers=False);ax.set(xticks=range(1,8),xticklabels=range(7),title=c,xlabel='Main-bracket wins')
    save(fig,'02_advancement_profiles')
    fig,ax=plt.subplots(figsize=(8,6));ax.scatter(d.adj_o,d.adj_d,alpha=.18,s=13,label='All entrants');f=d[d.rounds_won.ge(4)];ax.scatter(f.adj_o,f.adj_d,s=23,alpha=.65,label='Final Four');ax.scatter(champs.adj_o,champs.adj_d,s=60,marker='*',label='Champions');ax.invert_yaxis();ax.set(xlabel='Adjusted offense (higher better)',ylabel='Adjusted defense (lower better)',title='Offense and defense profiles');ax.legend();save(fig,'03_offense_defense')
    cols='adj_em adj_o adj_d tournament_seed wab_z sos_rank adj_efg_margin adj_tov_edge adj_reb_edge adj_ftr_margin last10_avg_margin three_par ret_same_min_pct exp_prior_seasons'.split();fig,ax=plt.subplots(figsize=(9,8));im=ax.imshow(corr.loc[cols,cols],cmap='coolwarm',vmin=-1,vmax=1);ax.set_xticks(range(len(cols)),cols,rotation=70,ha='right');ax.set_yticks(range(len(cols)),cols);fig.colorbar(im,ax=ax,label='Spearman rho');save(fig,'04_correlation')
    top=screen.dropna(subset=['partial_rank_seed_adjem_year']).assign(abs_r=lambda x:x.partial_rank_seed_adjem_year.abs()).nlargest(15,'abs_r').sort_values('partial_rank_seed_adjem_year');fig,ax=plt.subplots(figsize=(9,6));ax.barh(top.feature,top.partial_rank_seed_adjem_year);ax.axvline(0,color='black',lw=.7);ax.set(xlabel='Partial rank correlation with wins',title='Exploratory signal beyond seed, AdjEM and year');save(fig,'05_adjusted_screen')
    fig,ax=plt.subplots(figsize=(9,5))
    for name,s in fail[fail.validation.eq('loso')].groupby('model'):ax.plot(s.season,s.log_loss,marker='o',label=name)
    ax.set(xlabel='Held-out season',ylabel='Champion negative log probability',title='Phase 2 baseline failures');ax.legend();save(fig,'06_model_failures')
    ss=st[st.validation.eq('loso')].nlargest(15,'selection_rate').sort_values('selection_rate');fig,ax=plt.subplots(figsize=(9,5));ax.barh(ss.feature,ss.selection_rate);ax.set(xlim=(0,1),xlabel='Share of 16 outer folds selected',title='LASSO selection stability | LOSO');save(fig,'07_lasso_stability')
    fig,axs=plt.subplots(1,2,figsize=(10,4))
    for ax,c in zip(axs,['ret_same_min_pct','exp_prior_seasons']):
        s=sample(d,c);ax.boxplot([s.loc[s.rounds_won.eq(k),c] for k in range(7)],showfliers=False);ax.set(xticks=range(1,8),xticklabels=range(7),xlabel='Main-bracket wins',title=c)
    save(fig,'08_roster_profiles')
    quint=[];fig,axs=plt.subplots(1,2,figsize=(10,4))
    for ax,c in zip(axs,['adj_em','last10_avg_margin']):
        b=d.assign(bin=pd.qcut(d[c],5,duplicates='drop')).groupby('bin',observed=True).agg(x=(c,'median'),teams=('y','size'),sweet16=('made_s16',lambda x:m.flag(x).mean()),champion=('y','mean')).reset_index(drop=True);b['feature']=c;quint.append(b);ax.plot(b.x,b.sweet16,marker='o',label='Sweet 16');ax.plot(b.x,b.champion,marker='o',label='Champion');ax.set(xlabel=c,ylabel='Observed rate',title='Quintile profiles');ax.legend()
    save(fig,'09_nonlinearity');csv(pd.concat(quint),'quintile_profiles')
    (out/'run_manifest.json').write_text(json.dumps(dict(source_sha256=hsh,years=YEARS,rows=len(d),candidate_columns=len(cand),lasso_prediction_max_abs_diff=diff,notes=['Descriptive associations, no IID p-values','Roster screen quality ok and uncensored windows','Era split pre-NIL','Seed expected wins from other development seasons, not chronological','Raw correlation pairwise available cases']),indent=2)+'\n')
    print('Development:',len(d),'teams;',len(YEARS),'tournaments; source:',hsh);print('\nSEED RESULTS\n',seed.round(3).to_string(index=False));print('\nTOP ADJUSTED ASSOCIATIONS\n',top.sort_values('abs_r',ascending=False).round(4).to_string(index=False));print('\nLASSO STABILITY\n',ss.sort_values('selection_rate',ascending=False).round(4).to_string(index=False));print('LASSO maximum probability difference:',diff);print('Saved',out)
if __name__=='__main__':main()
