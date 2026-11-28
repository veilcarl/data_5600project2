"""Post-screen attribution with fixed specifications and the same out-of-fold fit rules."""
import numpy as np
import pandas as pd

from phase6 import CB, KEY, OLD_PRIVATE, OUT, P5_PREDICTORS, PRIVATE, RESTRICTED_YEARS, YEARS, h, js, load, output, portfolio, read
from evaluate import outer, paired_outputs
from bracket import graph_data
from experiments import Championship
from pairwise import Pairwise, results
from paths import strengths


def main():
    manifest=js(OUT/"frozen_inventory.json")
    assert js(OUT/"evaluation_manifest.json")["inventory_sha256"]==h(OUT/"frozen_inventory.json")
    preds=read(P5_PREDICTORS)
    graph=graph_data()
    game,_=results(graph)
    pairs=Pairwise(graph,strengths(preds),game)
    frame=preds.merge(read(PRIVATE/"fixed_path_predictors.csv"),on=KEY,validate="one_to_one").merge(
                  read(OLD_PRIVATE/"evaluation_labels.csv"),on=KEY,validate="one_to_one").copy()
    frame["team"]=frame.team_id.astype(str)
    base=portfolio()["CB-01"]["columns"]
    full=manifest["specs"]["CB-01_joint_path_em"]["columns"]
    added=[c for c in full if c not in base]
    assert added==["d_em_region_elite","x_em_burden","x_em_log_champ"]
    p4=load(CB/"scripts/04_predictor_experiments.py","phase6_followup_solver")
    entries={
        "CB-01":(base,"CB-01"),
        "CB-01_joint_path_em":(full,"CB-01"),
        "reference_plus_AdjEM":(base+["adj_em"],"CB-01"),
        "reference_plus_AdjEM_plus_elite":(base+["adj_em",added[0]],"reference_plus_AdjEM"),
        "reference_plus_AdjEM_plus_joint_path":(full+["adj_em"],"reference_plus_AdjEM"),
    }
    for field in added:
        entries["joint_without_"+field]=([c for c in full if c!=field],"CB-01_joint_path_em")
    model=Championship(frame,pairs,{},p4)
    def evaluate(window,years,warmup,candidates):
        rows=[]
        for mode in ("loso","forward"):
            for train,(y,) in outer(years,mode,warmup):
                actual=frame.iloc[model.by_season[y]].reset_index(drop=True)
                for name in candidates:
                    cols,reference=entries[name]
                    logp,_,_=model.ridge(train,(y,),tuple(cols),.3,mode)
                    p=np.exp(logp)
                    assert len(p)==(65 if y<=2010 else 68) and abs(p.sum()-1)<1e-12
                    result=p4.b.metrics(actual,p,logp).iloc[0].to_dict()
                    result.pop("champion")
                    rows.append(dict(model=name,reference=reference,category="post_screen_attribution",validation=mode,window=window,**result))
        return paired_outputs(pd.DataFrame(rows))

    per,board=evaluate("full",YEARS,8,tuple(entries))
    prior=read(OUT/"championship_leaderboard.csv")
    stable=prior[prior.model.isin(("CB-01","CB-01_joint_path_em"))].sort_values(["model","validation"])
    check=board[board.model.isin(stable.model)].sort_values(["model","validation"])
    np.testing.assert_allclose(check.log_loss,stable.log_loss,rtol=0,atol=1e-10)
    output(OUT/"strength_attribution_followup.csv",board)
    output(OUT/"strength_attribution_by_season.csv",per)
    scopes=pd.DataFrame(pairs.audit.values()).sort_values(["strength","season","validation","train_years"])
    output(PRIVATE/"strength_attribution_fit_scopes.csv",scopes)
    pair_audit_before=set(pairs.audit)
    _,corroborated=evaluate("post_screen_corroborated",RESTRICTED_YEARS,5,(
        "CB-01","CB-01_joint_path_em","reference_plus_AdjEM","reference_plus_AdjEM_plus_joint_path"))
    output(OUT/"strength_attribution_corroborated.csv",corroborated)
    additional=[v for k,v in pairs.audit.items() if k not in pair_audit_before]
    output(PRIVATE/"strength_attribution_corroborated_fit_scopes.csv",
           pd.DataFrame(additional).sort_values(["strength","season","validation","train_years"]))


if __name__=="__main__":
    main()
