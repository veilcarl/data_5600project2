"""Phase 5 internal diagnostics, development only; no database or network access."""
import os
for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[k]='1'
import argparse,json,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
from scipy.linalg import cho_factor,cho_solve
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

def load(n):
 s=importlib.util.spec_from_file_location(n,Path(__file__).with_name(n+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
p4=load('04_predictor_experiments');p5=load('05b_internal_features');b=p4.b;Y=tuple(b.YEARS);K=['season','team_id'];GRID=(.03,.3,3.)

def game_features(g):
 _,g=p5.game_features(g);g['home']=p5.flags(g.is_home);g['neutral']=p5.flags(g.neutral_site);g['site']=np.where(g.neutral,0,np.where(g.home,1,-1));g['obs']=100*(g.pts-g.opp_pts)/g.possessions;g['h3']=g.resid-300*g.site/g.possessions;g['venue']=np.nan;g['loo']=np.nan;v=[]
 for yr,x in g.groupby('season'):
  h=x[x.home & x.valid];ids=np.unique(np.r_[h.team_id,h.opp_id]);n=len(h);i=np.searchsorted(ids,h.team_id);j=np.searchsorted(ids,h.opp_id);X=np.zeros((n,len(ids)+1));X[np.arange(n),i]=1;X[np.arange(n),j]=-1;X[:,-1]=h.site;y=h.obs.to_numpy();A=X.T@X+np.diag(np.r_[np.full(len(ids),5.),0.]);cf=cho_factor(A);w=cho_solve(cf,X.T@y);r=y-X@w;lev=np.einsum('ij,ji->i',X,cho_solve(cf,X.T));assert (lev<1).all();loo=r/(1-lev)
  for k in [0,n//2,n-1]:
   wk=np.linalg.solve(A-np.outer(X[k],X[k]),X.T@y-X[k]*y[k]);np.testing.assert_allclose(loo[k],y[k]-X[k]@wk,atol=1e-8)
  tmp=pd.Series(loo,index=h.game_id);m=g.season.eq(yr);g.loc[m,'loo']=g.loc[m,'game_id'].map(tmp).to_numpy()*np.where(g.loc[m,'home'],1,-1);g.loc[m,'venue']=g.loc[m,'resid']-w[-1]*g.loc[m,'site'];v.append(dict(season=yr,valid_games=n,neutral_games=int(h.neutral.sum()),hca_em=w[-1],selection_day_games=int((x.game_date==x.selection_sunday_date).sum()/2)))
 rows=[]
 for key,x in g.groupby(K):
  a=dict(zip(K,key));a['game_coverage_diag']=x.valid.mean();a['game_missing_flag']=int(x.valid.mean()<.9)
  for name,col in [('raw','resid'),('h3','h3'),('venue','venue'),('loo','loo')]:
   r=x.loc[x.valid,col].dropna()
   if len(r)<10 or len(r)/len(x)<.9:continue
   for t in [5,10,15,20]:a[f'{name}_under{t}']=(r<-t).mean()
   a.update({name+'_over10':(r>10).mean(),name+'_center_under10':(r-r.mean()<-10).mean(),name+'_mean':r.mean(),name+'_sd':r.std(ddof=0)})
  z=x[x.game_date<x.selection_sunday_date];r=z.resid.dropna()
  if len(r)>=10 and len(r)/len(z)>=.9:a['raw_under10_no_sunday']=(r<-10).mean()
  rows.append(a)
 return pd.DataFrame(rows),pd.DataFrame(v)

def national(raw):
 out=[];f=['adj_efg_margin','adj_tov_edge','adj_reb_edge','adj_ftr_margin']
 for yr,g in raw.groupby('season'):
  g=g.copy();z=(g[f]-g[f].mean())/g[f].std(ddof=0);z.columns=['ff_efg_z','ff_tov_z','ff_reb_z','ff_ftr_z'];g=g.join(z);g['ff_floor']=z.min(axis=1);g['ff_positive_count']=(z>0).sum(axis=1);g['ff_elite_count']=(z>1).sum(axis=1);g['ff_weighted_unclipped']=z.to_numpy()@np.array([.47,.24,.21,.08]);g['ff_sd']=z.std(axis=1,ddof=0);g['conf_mean_em']=g.groupby('conference').adj_em.transform('mean');g['conf_top50']=g.rank_adj_em.le(50).groupby(g.conference).transform('sum');g['conf_bid_share']=b.flag(g.made_tournament).astype(int).groupby(g.conference).transform('mean');out.append(g[K+list(z.columns)+['ff_floor','ff_positive_count','ff_elite_count','ff_weighted_unclipped','ff_sd','conf_mean_em','conf_top50','conf_bid_share']])
 return pd.concat(out,ignore_index=True)

def inventory():
 base={k:tuple(p4.COMPACT[int(k[1:])-1].split()) for k in ['P02','P03','P05','P06','P13','P15','P16']};base.update(B12=tuple(b.RAW_BASE),A=('adj_em','log_seed'));s={};nested=[]
 def add(n,c,ref,cat='increment',nest=False):
  s[n]=(n,cat,tuple(dict.fromkeys(c)),ref,'full')
  if nest:nested.append(n)
 for n,c in base.items():add(n,c,n,'reference',True)
 resid=[f'{r}_under{t}' for r in ['raw','h3','venue','loo'] for t in [5,10,15,20]]+[f'{r}_{m}' for r in ['raw','h3','venue','loo'] for m in ['mean','sd','over10','center_under10']]+['raw_under10_no_sunday','game_coverage_diag','game_missing_flag']
 fam='inside_trapezoid trapezoid_extended_margin trapezoid_margin tempo_z tempo_extremeness tempo_em_interaction balance_floor_z balance_gap_z worst_eff_rank both_top25 both_top40 off_z def_z conference_bids conference_3plus conference_4plus conf_bid_share conf_mean_em conf_top50 ffi_adj ff_weighted_unclipped ff_floor ff_positive_count ff_elite_count ff_sd ff_efg_z ff_tov_z ff_reb_z ff_ftr_z'.split()
 for n in ['P03','P06']:
  for f in resid+fam:add(n+'+'+f,base[n]+(f,),n)
 combos={'raw10':['raw_under10'],'venue10':['venue_under10'],'loo10':['loo_under10'],'recent':['game_recent10_change'],'trap':['inside_trapezoid'],'balance':['balance_floor_z'],'bids':['conference_bids'],'ff':['ff_floor'],'raw_recent':['raw_under10','game_recent10_change'],'raw_trap':['raw_under10','inside_trapezoid'],'raw_balance':['raw_under10','balance_floor_z'],'raw_bids':['raw_under10','conference_bids'],'raw_ff':['raw_under10','ff_floor'],'venue_recent':['venue_under10','game_recent10_change'],'loo_recent':['loo_under10','game_recent10_change'],'raw_all':['raw_under10','game_recent10_change','balance_floor_z','conference_bids','ff_floor'],'raw_reb':['raw_under10','adj_orb_pct','adj_drb_pct']}
 for n in ['P03','P06','P05']:
  for tag,fs in combos.items():add(n+'_'+tag,base[n]+tuple(fs),n,'combined',True)
 for n in ['P13','P15','P16','A','P02']:
  for tag in ['raw10','venue10','loo10','raw_recent']:add(n+'_'+tag,base[n]+tuple(combos[tag]),n,'combined',True)
 for n in ['P06','P05']:
  for r in ['raw','venue','loo']:
   for t in [5,15,20]:add(n+f'_{r}{t}',base[n]+(f'{r}_under{t}',),n,'combined',True)
 for tag,fs in {'efficiency_split':['off_z','def_z'],'trapezoid_exact':['trapezoid_margin','trapezoid_outside_pace'],'four_components':['ff_efg_z','ff_tov_z','ff_reb_z','ff_ftr_z'],'conf_strength':['conference_bids','conf_mean_em'],'raw_coverage_control':['raw_under10','game_coverage_diag','game_missing_flag'],'raw_volatility_control':['raw_under10','raw_mean','raw_sd']}.items():add('P06_'+tag,base['P06']+tuple(fs),'P06','combined',True)
 return s,nested,[n for n in nested if 'ap_poll_week6' not in s[n][2]]
def run(d,out):
 s,nested,free=inventory();e=p4.E(d);extra=sorted(set(c for x in s.values() for c in x[2])-set(e.cols));e.cols+=extra;e.num=np.column_stack([e.num,d[extra].to_numpy(float)]);rows=[];co=[];choices=[];pred=[]
 def rec(tr,te,sp,C,mode,inner=np.nan,sel=None):
  e.record(tr,te,sp,C,mode,rows,co,inner,sel)
  if sp[1]=='nested' or sp[0] in ['P03','P06','P05','P06_raw10','P03_raw10','P05_raw10','P06_venue10','P06_loo10']:
   _,lp,_,_=e.eval(tr,te,sp[2],C);z=d[d.season.isin(te)];pred.extend(dict(validation=mode,season=te[0],model=sp[0],team_id=int(t),probability=float(p),champion=int(y)) for t,p,y in zip(z.team_id,np.exp(lp),z.y))
 for mode in ['loso','forward']:
  for tr,te in e.splits(Y,mode):
   for sp in s.values():rec(tr,te,sp,.3,mode)
   cache={(id,c):e.score(tr,mode,s[id][2],c) for id in nested for c in GRID}
   for id in ['P03','P06','P05','P13','P16','B12','A','P02']:
    c=min(GRID,key=lambda c:cache[id,c]);rec(tr,te,('T_'+id,'reference',s[id][2],id,'full'),c,mode,cache[id,c],id)
   for poolname,pool in [('all',nested),('apfree',free)]:
    cand=[(cache[id,c],len(s[id][2])+int('ap_poll_week6' in s[id][2]),c,id) for id in pool for c in GRID];best=min(cand);near=min((x for x in cand if x[0]<=best[0]+.05),key=lambda x:(x[1],x[2],x[0],x[3]))
    for rule,v in [('min',best),('conservative',near)]:
     val,_,c,id=v;sp=s[id];name='N_'+poolname+'_'+rule;rec(tr,te,(name,'nested',sp[2],'P05' if poolname=='apfree' else 'P06','full'),c,mode,val,id);choices.append(dict(validation=mode,season=te[0],model=name,selected=id,C=c,inner_loss=val,inner_min=best[0],candidates=len(cand),features=';'.join(sp[2])))
   print('done',mode,te[0],flush=True)
  e.pre.cache_clear();e.eval.cache_clear()
 r=pd.DataFrame(rows);r.to_csv(out/'season_scores.csv',index=False);pd.DataFrame(pred).to_csv(out/'season_predictions.csv',index=False);pd.DataFrame(co).to_csv(out/'fold_coefficients.csv',index=False);pd.DataFrame(choices).to_csv(out/'nested_choices.csv',index=False)
 r['ref_model']=np.where(r.category.eq('nested'),'T_'+r.reference,r.reference);ref=r[['validation','season','model','log_loss']].rename(columns={'model':'ref_model','log_loss':'reference_loss'});r=r.merge(ref,on=['validation','season','ref_model'],validate='many_to_one');r['delta']=r.log_loss-r.reference_loss
 summary=r.groupby(['validation','model','category','reference']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),brier=('brier','mean'),top1=('top1','sum'),top5=('top5','sum'),top10=('top10','sum'),mean_rank=('rank','mean'),delta=('delta','mean'),wins=('delta',lambda a:(a<-1e-10).sum())).reset_index().sort_values(['validation','log_loss']);summary.to_csv(out/'leaderboard.csv',index=False)
 pd.DataFrame([dict(model=n,category=x[1],features=';'.join(x[2]),reference=x[3],nested=n in nested,apfree=n in free) for n,x in s.items()]).to_csv(out/'inventory.csv',index=False)
 diag=[];focus='raw_under10 h3_under10 venue_under10 loo_under10 raw_center_under10 raw_over10 raw_mean raw_sd game_coverage_diag game_missing_flag raw_under10_no_sunday game_recent10_change'.split()
 for window,years in [('full',Y),('reliable_venue',tuple(y for y in Y if y>=2008)),('high_quality',tuple(y for y in Y if y not in [2005,2012,2013]))]:
  for mode in ['loso','forward']:
   for tr,te in e.splits(years,mode):
    for n in ['P03','P06','P05']:
     base=s[n][2];loss0=e.eval(tr,te,base,.3)[0]
     for f in focus:
      loss,lp,names,w=e.eval(tr,te,base+(f,),.3);diag.append(dict(window=window,validation=mode,season=te[0],base=n,feature=f,coefficient=w[names.index(f)],loss=loss,reference_loss=loss0,delta=loss-loss0))
  e.pre.cache_clear();e.eval.cache_clear()
 di=pd.DataFrame(diag);di.to_csv(out/'residual_fold_diagnostics.csv',index=False);ds=di.groupby(['window','validation','base','feature']).agg(seasons=('season','size'),log_loss=('loss','mean'),reference_loss=('reference_loss','mean'),delta=('delta','mean'),coef_mean=('coefficient','mean'),coef_min=('coefficient','min'),coef_max=('coefficient','max'),wins=('delta',lambda x:(x<-1e-10).sum())).reset_index();ds.to_csv(out/'residual_diagnostics.csv',index=False)
 rng=np.random.default_rng(5600);boot=[]
 for (mode,id),z in r.groupby(['validation','model']):
  if id.startswith('N_') or id in ['P06_raw10','P03_raw10','P05_raw10','P06_venue10','P06_loo10']:
   a=z.delta.to_numpy();v=rng.choice(a,(5000,len(a)),replace=True).mean(1);boot.append(dict(validation=mode,model=id,delta=a.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
 pd.DataFrame(boot).to_csv(out/'paired_bootstrap.csv',index=False)
 return summary,ds,len(s),len(nested),len(free)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--games',type=Path,default=Path('crystal_ball/data/raw/phase5_team_games.csv'));p.add_argument('--phase5a',type=Path,default=Path('crystal_ball/results/phase5a'));p.add_argument('--internal',type=Path,default=Path('crystal_ball/results/phase5_internal'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase5_diagnostics'));a=p.parse_args();out=a.out;out.mkdir(parents=True,exist_ok=True)
 raw=b.source_data(a.source);d=b.field_data(raw,None);dg,venues=game_features(pd.read_csv(a.games));venues.to_csv(out/'venue_audit.csv',index=False);old=pd.read_csv(a.internal/'development_features.csv');ea=pd.read_csv(a.phase5a/'existing_features.csv');digest=p5.hashfile(a.source);im=json.loads((a.internal/'manifest.json').read_text());am=json.loads((a.phase5a/'manifest.json').read_text());assert digest==im['source_sha256']==am['source_sha256'];assert p5.hashfile(a.games)==im['raw_sha256']['phase5_team_games.csv']
 d=d.merge(old,on=K,validate='one_to_one').merge(ea,on=K,validate='one_to_one').merge(dg,on=K,validate='one_to_one').merge(national(raw),on=K,validate='one_to_one');assert len(d)==1070;np.testing.assert_allclose(d.raw_under10,d.game_under10_share,equal_nan=True);d['conference_3plus']=(d.conference_bids>=3).astype(int);d['conference_4plus']=(d.conference_bids>=4).astype(int);d['tempo_em_interaction']=d.adj_em*d.tempo_z
 s,_,_=inventory();new=sorted(set(c for x in s.values() for c in x[2])-set(b.BROAD)-{'log_seed','sos_z'});d[K+new].to_csv(out/'diagnostic_features.csv',index=False);pd.DataFrame({'feature':new,'available':[d[c].notna().sum() for c in new],'champions_available':[d.loc[d.y==1,c].notna().sum() for c in new]}).to_csv(out/'coverage.csv',index=False)
 desc='raw_under10 venue_under10 loo_under10 raw_mean raw_sd raw_center_under10 raw_over10 adj_em log_seed ft_pct ap_poll_week6 game_coverage_diag adj_tempo sos_rank ffi_adj ff_weighted_unclipped'.split();d[desc].corr(method='spearman').to_csv(out/'correlations.csv');d.groupby('tournament_seed')[['raw_under10','venue_under10','loo_under10','raw_mean','raw_sd','game_coverage_diag']].agg(['count','mean','median']).to_csv(out/'seed_profiles.csv');d.loc[d.y==1,K+['team']+desc].to_csv(out/'champion_profiles.csv',index=False)
 print('Feature construction complete',len(d),flush=True);summary,ds,n,nn,nf=run(d,out)
 prev=pd.read_csv(a.internal/'screen.csv');mapping={'P03':'P03','P06':'P06','P03_raw10':'P03+game_under10_share','P06_raw10':'P06+game_under10_share'};check=summary[summary.model.isin(mapping)].assign(previous=lambda x:x.model.map(mapping)).merge(prev[['validation','model','log_loss']],left_on=['validation','previous'],right_on=['validation','model'],suffixes=('','_previous'),validate='one_to_one');err=(check.log_loss-check.log_loss_previous).abs().max();assert len(check)==8 and err<1e-8;check.to_csv(out/'replay.csv',index=False)
 z=summary[summary.model.str.startswith('P06+') & summary.model.str.contains(r'under(?:5|10|15|20)$') & ~summary.model.str.contains('center')].copy();z['variant']=z.model.str.split('+').str[-1].str.split('_under').str[0];z['threshold']=z.model.str.extract(r'under(\d+)$').astype(int)
 for mode in ['loso','forward']:
  fig,ax=plt.subplots(figsize=(8,4.6))
  for name,x in z[z.validation==mode].groupby('variant'):
   x=x.sort_values('threshold');ax.plot(x.threshold,x.delta,marker='o',label=name)
  ax.axhline(0,linestyle='--');ax.set(xlabel='Underperformance threshold (points per 100 possessions)',ylabel='Log-loss change vs P06',title=f'Threshold sensitivity — {mode}');ax.legend();fig.tight_layout();fig.savefig(out/f'threshold_{mode}.png',dpi=160);plt.close(fig)
  t=summary[(summary.validation==mode)&summary.category.isin(['reference','combined','nested'])].head(12);fig,ax=plt.subplots(figsize=(9,5));ax.barh(t.model[::-1],t.log_loss[::-1]);ax.set(xlabel='Champion log loss (lower is better)',title=f'Leading fixed and nested models — {mode}');fig.tight_layout();fig.savefig(out/f'leaderboard_{mode}.png',dpi=160);plt.close(fig)
 fig,ax=plt.subplots(figsize=(8,5));ds[(ds.window=='full')&(ds.base=='P06')].pivot(index='feature',columns='validation',values='coef_mean').plot.barh(ax=ax);ax.axvline(0);ax.set(xlabel='Mean standardized coefficient',title='Residual coefficient diagnostics');fig.tight_layout();fig.savefig(out/'residual_coefficients.png',dpi=160);plt.close(fig)
 fig,ax=plt.subplots(figsize=(8,4));ax.plot(venues.season,venues.hca_em,marker='o');ax.axvline(2007.5,linestyle='--');ax.set(ylabel='Estimated home advantage per 100 possessions',xlabel='Season',title='National within-season home advantage (early venue flags unreliable)');fig.tight_layout();fig.savefig(out/'venue.png',dpi=160);plt.close(fig)
 (out/'manifest.json').write_text(json.dumps(dict(source_sha256=digest,games_sha256=p5.hashfile(a.games),phase5a_sha256=p5.hashfile(a.phase5a/'existing_features.csv'),internal_sha256=p5.hashfile(a.internal/'development_features.csv'),rows=len(d),years=Y,fixed_specs=n,nested_specs=nn,apfree_nested_specs=nf,grid=GRID,replay_error=float(err),notes=['Exploratory fixed screens; nested pool informed by previous development outcomes','Normalized sigmoid ridge; fold-local medians/scaling','Venue fit national predictor-only same season, 5 ridge on team effects, unpenalized site; early neutral flags unavailable','LOO exact for fixed ridge game margin proxy, not MacFax ratings or pregame forecasting','Selection Sunday omission only removes games from aggregates, not stored ratings','AP encoding provisional; AP-free nested selection included','No reserved outcomes used']),indent=2)+'\n');print(summary.groupby('validation').head(15).round(4).to_string(index=False));print('Saved',out,flush=True)
if __name__=='__main__':main()
