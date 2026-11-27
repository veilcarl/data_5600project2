"""Phase 5A: outcome-blind feature construction, development-only descriptive audit."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd

KEY=['season','team_id']
YEARS=[y for y in range(2005,2022) if y!=2020]

def flag(s):
    return s.astype(str).str.lower().map({'true':True,'false':False,'t':True,'f':False,'1':True,'0':False}).eq(True)

def boundary(g):
    e=g.adj_em.to_numpy(float); p=g.adj_tempo.to_numpy(float)
    if not np.isfinite(e).all() or not np.isfinite(p).all(): raise ValueError('Missing national rating')
    floor=np.quantile(e,.97); top=e.max()+max(.5,.02*(e.max()-floor))
    elite=p[e>=floor]; pool=elite if len(elite)>=10 else p
    def bounds(x): return x.min()-.75,np.quantile(x,.30),np.quantile(x,.75),x.max()+.75
    a,b,c,d=bounds(pool)
    if not a<b<c<d: a,b,c,d=bounds(p)
    if not a<b<c<d: raise ValueError('Degenerate trapezoid')
    return floor,top,a,b,c,d,len(elite)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--source',type=Path,default=Path('data/processed/champion_checklist_v3.csv')); ap.add_argument('--out',type=Path,default=Path('crystal_ball/results/phase5a')); args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    raw=pd.read_csv(args.source,low_memory=False)
    raw=raw.loc[raw.season.isin(YEARS)&~flag(raw.is_reclassifying)].copy()
    assert not raw.duplicated(KEY).any()
    blocks=[]; bounds=[]
    for year,g in raw.groupby('season',sort=True):
        g=g.copy(); f,t,a,b,c,d,n=boundary(g); p=g.adj_tempo.to_numpy(); e=g.adj_em.to_numpy()
        xmin=np.where(p<=b,t+(f-t)*(p-a)/(b-a),np.where(p<c,f,f+(t-f)*(p-c)/(d-c)))
        in_x=(p>=a)&(p<=d)
        g['trapezoid_margin']=np.where(in_x,e-xmin,np.nan)
        g['inside_trapezoid']=(in_x&(e>=xmin)&(e<=t)).astype(int)
        g['trapezoid_outside_pace']=(~in_x).astype(int)
        # Continuous extension, deliberately separate from exact MacFax margin.
        g['trapezoid_extended_margin']=e-xmin
        for col,sign,out in [('adj_o',1,'off_z'),('adj_d',-1,'def_z'),('adj_tempo',1,'tempo_z')]:
            g[out]=sign*(g[col]-g[col].mean())/g[col].std(ddof=0)
        g['tempo_extremeness']=g.tempo_z.abs()
        g['balance_floor_z']=g[['off_z','def_z']].min(axis=1)
        g['balance_gap_z']=(g.off_z-g.def_z).abs()
        g['worst_eff_rank']=g[['rank_adj_o','rank_adj_d']].max(axis=1)
        g['both_top25']=((g.rank_adj_o<=25)&(g.rank_adj_d<=25)).astype(int)
        g['both_top40']=((g.rank_adj_o<=40)&(g.rank_adj_d<=40)).astype(int)
        fld=g.loc[flag(g.made_tournament)].copy(); assert len(fld) in (65,68) and fld.conference.notna().all()
        fld['conference_bids']=fld.groupby('conference').team_id.transform('size')
        blocks.append(fld);bounds.append(dict(season=year,national_teams=len(g),elite_teams=n,em_floor=f,em_top=t,left_top=a,left_bottom=b,right_bottom=c,right_top=d))
    d=pd.concat(blocks,ignore_index=True); d['y']=flag(d.champion).astype(int);d['f4']=flag(d.made_f4).astype(int)
    assert len(d)==1070 and d.groupby('season').y.sum().eq(1).all()
    feats=['inside_trapezoid','trapezoid_margin','trapezoid_outside_pace','trapezoid_extended_margin','off_z','def_z','tempo_z','tempo_extremeness','balance_floor_z','balance_gap_z','worst_eff_rank','both_top25','both_top40','conference_bids']
    d[KEY+feats].to_csv(args.out/'existing_features.csv',index=False)
    d.loc[d.y.eq(1),KEY+['team','conference','tournament_seed','rank_adj_o','rank_adj_d','adj_em','adj_tempo']+feats].to_csv(args.out/'champion_profiles.csv',index=False)
    pd.DataFrame(bounds).to_csv(args.out/'trapezoid_boundaries.csv',index=False)
    tests={'inside_trapezoid':d.inside_trapezoid.eq(1),'both_top25':d.both_top25.eq(1),'both_top40':d.both_top40.eq(1),'conference_3plus':d.conference_bids.ge(3),'top2_week6_unranked':d.tournament_seed.le(2)&d.ap_poll_week6.isna(),'top2_week6_ranked':d.tournament_seed.le(2)&d.ap_poll_week6.notna()}
    rows=[]
    for name,mask in tests.items():
        for subset,m in [('meets',mask),('does_not_meet',~mask)]:
            g=d[m]; rows.append(dict(rule=name,subset=subset,teams=len(g),champions=int(g.y.sum()),final_four=int(g.f4.sum()),title_rate=g.y.mean(),final_four_rate=g.f4.mean()))
    result=pd.DataFrame(rows);result.to_csv(args.out/'hypothesis_counts.csv',index=False)
    coverage=d[feats].notna().sum().rename('n').rename_axis('feature').reset_index(); coverage.to_csv(args.out/'coverage.csv',index=False)
    d.groupby('conference_bids').agg(teams=('y','size'),champions=('y','sum'),final_four=('f4','sum')).to_csv(args.out/'conference_bid_counts.csv')
    (args.out/'manifest.json').write_text(json.dumps({'source_sha256':hashlib.sha256(args.source.read_bytes()).hexdigest(),'years':YEARS,'rows':len(d),'national_basis':'v3 non-reclassifying D1; approximate API population','note':'No historical test outcomes analyzed; thresholds descriptive; exact margin undefined outside pace range; extended margin is experimental.'},indent=2))
    print(result.to_string(index=False));print('\nChampions outside trapezoid:');print(d.loc[d.y.eq(1)&d.inside_trapezoid.eq(0),['season','team','adj_em','adj_tempo','trapezoid_margin']].to_string(index=False));print('\nSaved',args.out)
if __name__=='__main__': main()
