"""Supplementary diagnostic controls; run after 05c. No DB or network."""
import os
for k in ['OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS']:os.environ[k]='1'
import argparse,importlib.util
from pathlib import Path
import numpy as np,pandas as pd
s=importlib.util.spec_from_file_location('diag',Path(__file__).with_name('05c_internal_diagnostics.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);p4=m.p4;b=m.b

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv'));p.add_argument('--games',type=Path,default=Path('crystal_ball/data/raw/phase5_team_games.csv'));p.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase5_diagnostics'));a=p.parse_args();d=b.field_data(b.source_data(a.source),None).merge(pd.read_csv(a.out/'diagnostic_features.csv'),on=m.K,validate='one_to_one');g=pd.read_csv(a.games);assert m.p5.hashfile(a.games)==__import__('json').loads((a.out/'manifest.json').read_text())['games_sha256'];g['home']=m.p5.flags(g.is_home);g['neutral']=m.p5.flags(g.neutral_site);g['home_site']=g.home&~g.neutral;g['away_site']=~g.home&~g.neutral;g['site']=g.home_site.astype(int)-g.away_site.astype(int);g['valid']=g.possessions.gt(0)&g.fga.gt(0)&g.opp_fga.gt(0)&g.opp_adj_em.notna()&g.team_adj_em.notna();g['resid']=((g.pts-g.opp_pts)*100/g.possessions+g.opp_adj_em-g.team_adj_em).where(g.valid)
 # Use coverage gate from previous stage. Shares of all games; venue mix is uncertain 2005-07 and 2012-13.
 x=g.groupby(m.K).agg(home_share=('home_site','mean'),away_share=('away_site','mean'),neutral_share=('neutral','mean'),site_balance=('site','mean'),mean_opp_em=('opp_adj_em','mean')).reset_index();d=d.merge(x,on=m.K,validate='one_to_one');d['tempo_em_interaction']=d.adj_em*d.tempo_z
 cols=['raw_under10','venue_under10','loo_under10','home_share','away_share','neutral_share','site_balance','mean_opp_em','adj_em','log_seed','raw_mean','raw_sd'];d[cols].corr(method='spearman').to_csv(a.out/'schedule_correlations.csv');d[m.K+cols[:8]].to_csv(a.out/'schedule_features.csv',index=False)
 e=p4.E(d);extra=sorted(set(cols+['tempo_z','tempo_em_interaction','game_recent10_change'])-set(e.cols));e.cols+=extra;e.num=np.column_stack([e.num,d[extra].to_numpy(float)]);rows=[];cf=[]
 for window,years in [('full',m.Y),('venue_quality',tuple(y for y in m.Y if y>=2008 and y not in (2012,2013)))]:
  for mode in ['loso','forward']:
   for tr,te in e.splits(years,mode):
    for base in ['P06','P05']:
     fs=tuple(p4.COMPACT[int(base[1:])-1].split());ref=e.eval(tr,te,fs,.3)[0]
     for name,add in {'base':(), 'raw':('raw_under10',),'venue':('venue_under10',),'loo':('loo_under10',),'schedule':('home_share','neutral_share'),'raw_schedule':('raw_under10','home_share','neutral_share'),'raw_opp':('raw_under10','mean_opp_em'),'raw_both':('raw_under10','home_share','neutral_share','mean_opp_em'),'raw_center_scale':('raw_under10','raw_mean','raw_sd'),'tempo_hierarchy':('tempo_z','tempo_em_interaction')}.items():
      loss,lp,n,w=e.eval(tr,te,fs+add,.3);rows.append(dict(window=window,validation=mode,season=te[0],base=base,model=name,loss=loss,delta=loss-ref,raw_coef=w[n.index('raw_under10')] if 'raw_under10' in n else np.nan))
 r=pd.DataFrame(rows);r.to_csv(a.out/'schedule_fold_scores.csv',index=False);s=r.groupby(['window','validation','base','model']).agg(seasons=('season','size'),log_loss=('loss','mean'),delta=('delta','mean'),raw_coef=('raw_coef','mean')).reset_index();s.to_csv(a.out/'schedule_sensitivity.csv',index=False);print(s.round(4).to_string(index=False))
if __name__=='__main__':main()
