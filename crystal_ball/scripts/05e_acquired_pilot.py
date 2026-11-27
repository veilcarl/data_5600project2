"""Development-only pilot on acquired AP and strict starter-gated player aggregates."""
import os
for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']: os.environ[k]='1'
import argparse, hashlib, json, zipfile, importlib.util
from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
s=importlib.util.spec_from_file_location('p4',Path(__file__).with_name('04_predictor_experiments.py'));p4=importlib.util.module_from_spec(s);s.loader.exec_module(p4);b=p4.b
K=['season','team_id'];Y=tuple(b.YEARS);MODERN=tuple(y for y in Y if y>=2014)
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--zip',type=Path,default=Path.home()/'Downloads/phase5_acquired_features.zip');p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--games',type=Path,default=Path('crystal_ball/data/raw/phase5_team_games.csv'));p.add_argument('--diag',type=Path,default=Path('crystal_ball/results/phase5_diagnostics/diagnostic_features.csv'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase5_acquired_pilot'));a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 z=zipfile.ZipFile(a.zip);assert z.testzip() is None
 def get(suffix):
  n=[x for x in z.namelist() if x.endswith(suffix)];assert len(n)==1;return pd.read_csv(z.open(n[0]))
 raw=b.source_data(a.source);d=b.field_data(raw,None);ap=get('/ap_polls.csv');assert not ap.duplicated(K+['kind']).any();assert ap.poll_completeness.eq('complete').all();assert set(ap.ranking_status)=={'ranked','unranked'}
 assert ap['rank'].notna().equals(ap.ranking_status.eq('ranked'));assert set(ap.season)==set(Y)
 for kind,name in [('preseason','pre'),('week6','w6')]:
  x=ap[ap.kind==kind][K+['rank']].rename(columns={'rank':name+'_rank'}); d=d.merge(x,on=K,validate='one_to_one');d[name+'_ranked']=d[name+'_rank'].notna().astype(float);d[name+'_rank']=d[name+'_rank'].fillna(26.)
 assert len(d)==1070;np.testing.assert_array_equal(d.w6_rank,d.ap_poll_week6);np.testing.assert_array_equal(d.w6_ranked,d.ap_ranked)
 d['ap_change']=d.pre_rank-d.w6_rank;d['pre_unranked_top2']=((d.pre_rank==26)&(d.tournament_seed<=2)).astype(float)
 d=d.merge(pd.read_csv(a.diag)[K+['raw_under10','inside_trapezoid','game_recent10_change']],on=K,validate='one_to_one');assert len(d)==1070
 pp=pd.concat([pd.read_csv(z.open(n)) for n in z.namelist() if '/player_box_inputs/' in n and n.endswith('.csv')],ignore_index=True);assert not pp.duplicated(K+['player_id']).any();assert set(pp.season)==set(Y);assert (pp.minutes>0).all();np.testing.assert_allclose(pp.fixed_box_production_per_40,40*pp.production_numerator/pp.minutes,rtol=1e-9,atol=1e-8)
 games=pd.read_csv(a.games);games=games[games.game_date<games.selection_sunday_date].copy();games['expected']=200+25*(games.period_count-2).clip(lower=0);den=games.groupby(K).agg(expected=('expected','sum'),unknown=('period_count',lambda x:x.isna().sum()),n=('game_id','size'))
 tot=pp.groupby('season')[['production_numerator','minutes']].sum();prior=(40*tot.production_numerator/tot.minutes).to_dict();rows=[]
 for key,x in pp.groupby(K):
  if key not in den.index:continue
  ex=den.loc[key];m=x.minutes.sum();cov=m/ex.expected if ex.expected>0 else np.nan; y=dict(zip(K,key));y.update(pq_minute_coverage=cov,pq_unknown_period_games=int(ex.unknown),pq_observed_minutes=float(m));
  if not (.9<=cov<=1.03 and ex.unknown==0):rows.append(y);continue
  x=x.copy();x['pq']=(40*x.production_numerator+200*prior[key[0]])/(x.minutes+200);q=x[x.minutes>=.2*ex.expected/5].sort_values(['pq','player_id'],ascending=[False,True]);
  if len(q)<3:rows.append(y);continue
  star=q.iloc[0];cast=x[x.player_id!=star.player_id];top=x.nlargest(8,'minutes');mean=np.average(x.pq,weights=x.minutes);cm=np.average(cast.pq,weights=cast.minutes);val=x.minutes*np.maximum(x.pq-prior[key[0]],0);y.update(pq_star=star.pq,pq_second=q.iloc[1].pq,pq_top3=q.head(3).pq.mean(),pq_rotation=mean,pq_top8=np.average(top.pq,weights=top.minutes),pq_cast=cm,pq_gap=star.pq-cm,pq_sd=np.sqrt(np.average((x.pq-mean)**2,weights=x.minutes)),pq_above_mean=val.sum()/m,pq_bench_per200min=x.nonstarter_points.sum()/(m/200));rows.append(y)
 f=pd.DataFrame(rows);d=d.merge(f,on=K,how='left',validate='one_to_one');fs=[c for c in f if c.startswith('pq_') and c not in ['pq_minute_coverage','pq_unknown_period_games','pq_observed_minutes']];d[K+['pre_rank','pre_ranked','w6_rank','w6_ranked','ap_change','pre_unranked_top2']+list(f.columns[2:])].to_csv(a.out/'features.csv',index=False)
 cov=d.groupby('season').agg(teams=('team_id','size'),eligible=('pq_rotation','count'),mean_minutes_coverage=('pq_minute_coverage','mean'));cov.to_csv(a.out/'coverage.csv');print(cov.to_string());
 h=d.assign(preseason_ranked=d.pre_ranked.eq(1),top2=d.tournament_seed.le(2));h.groupby(['top2','preseason_ranked']).agg(teams=('y','size'),champions=('y','sum'),final_four=('made_f4',lambda x:b.flag(x).sum())).to_csv(a.out/'preseason_hypothesis.csv') if 'made_f4' in h else None
 # use actual outcome column if named differently
 print('round columns',[c for c in d if 'f4' in c or 'four' in c]);
 e=p4.E(d);extra=['pre_rank','pre_ranked','ap_change','pre_unranked_top2','raw_under10','inside_trapezoid','game_recent10_change']+fs;e.cols+=extra;e.num=np.column_stack([e.num,d[extra].to_numpy(float)]);specs=[]
 bases={'P03':('log_seed','ap_poll_week6','ft_pct'),'P05':('adj_em','log_seed','ft_pct'),'P03_raw_trap':('log_seed','ap_poll_week6','ft_pct','raw_under10','inside_trapezoid')}
 for n,cols in bases.items():
  for label,add in [('base',()),('pre',('pre_rank','pre_ranked')),('change',('ap_change',)),('top2_unranked',('pre_unranked_top2',))]:specs.append(('ap',n,label,cols+add))
 for n,cols in bases.items():
  specs.append(('player',n,'base',cols));specs.extend(('player',n,c,cols+(c,)) for c in fs)
  specs.append(('player',n,'quality_group',cols+('pq_star','pq_cast')))
 rows=[]
 for window,base,label,cols in specs:
  years=Y if window=='ap' else MODERN
  for mode in ['loso','forward']:
   folds=e.splits(years,mode) if window=='ap' or mode=='loso' else [(tuple(v for v in years if v<y),(y,)) for y in years[4:]]
   for tr,te in folds:e.record(tr,te,(base+'+'+label,'pilot',cols,base,window),.3,mode,rows,[])
 r=pd.DataFrame(rows);r.to_csv(a.out/'season_scores.csv',index=False);g=r.groupby(['window','validation','reference','model']).agg(seasons=('season','size'),log_loss=('log_loss','mean'),brier=('brier','mean'),top5=('top5','sum')).reset_index();ref=g[g.model.str.endswith('+base')][['window','validation','reference','log_loss']].rename(columns={'log_loss':'baseline_loss'});g=g.merge(ref,on=['window','validation','reference'],validate='many_to_one');g['delta']=g.log_loss-g.baseline_loss;g=g.sort_values(['window','validation','log_loss']);g.to_csv(a.out/'leaderboard.csv',index=False);print(g.groupby(['window','validation']).head(7).round(4).to_string(index=False));
 fig,ax=plt.subplots(figsize=(8,4));ax.bar(cov.index.astype(str),cov.eligible/cov.teams);ax.set(ylim=(0,1),ylabel='Share eligible',title='Player aggregate minute-coverage gate');ax.tick_params(axis='x',rotation=45);fig.tight_layout();fig.savefig(a.out/'player_coverage.png',dpi=150);plt.close(fig)
 (a.out/'manifest.json').write_text(json.dumps({'zip_sha256':hashlib.sha256(a.zip.read_bytes()).hexdigest(),'rows':len(d),'player_rows':len(pp),'ap_rows':len(ap),'week6_disagreements':0,'specifications':len(specs),'player_years':MODERN,'notes':['Exploratory fixed C=.3; AP full 16 seasons; player 7 seasons LOSO and 3 forward after 4-season warmup.','Starter-gated aggregated inputs; minute coverage proxy only, not independently verified game coverage.','Date-exclusive expected minutes, no strict recomputation of legacy ratings.','PQ shrinkage 200 minutes, same-season national observed minute-weighted mean, qualified >=20% of date-exclusive expected individual minutes.','Bench points per 200 observed team minutes, not actual game count.','No reserved outcomes used.']},indent=2)+'\n')
if __name__=='__main__':main()
