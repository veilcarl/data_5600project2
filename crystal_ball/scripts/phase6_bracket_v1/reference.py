"""Independently reproduce the eight archived tournament models."""
import numpy as np
import pandas as pd

from phase6 import CB, GRID, KEY, OLD, OLD_PRIVATE, OUT, P5_PREDICTORS, PRIVATE, YEARS, check_field, load, output, portfolio, read, verify_inputs, write_json

from evaluate import engine_class, outer


def main():
    verify_inputs()
    pred=read(P5_PREDICTORS)
    labels=read(OLD_PRIVATE/"evaluation_labels.csv")
    check_field(pred)
    assert pred[KEY].equals(labels[KEY]) and labels.season.isin(YEARS).all()
    data=pred.merge(labels,on=KEY,validate="one_to_one").copy()
    data["team"]=data.team_id.astype(str)
    p4=load(CB/"scripts/04_predictor_experiments.py","phase6_reference_solver")
    engine=engine_class(p4)(data,[c for c in pred if c not in KEY],"median")
    archive=portfolio()
    truth=read(OLD/"season_paired_differences.csv")
    b12=read(OLD_PRIVATE/"benchmark_season_scores.csv")
    target=pd.concat([truth[truth.model.isin({r["source_model"] for r in archive.values()})],
                      b12[b12.model.eq("B12_ridge")]])[["model","validation","season","log_loss"]]
    assert not target.duplicated(["model","validation","season"]).any()
    rows=[]
    predictions=[]
    for mode in ("loso","forward"):
        for train,test in outer(YEARS,mode,8):
            tr=data[data.season.isin(train)]
            vol=data[data.season.isin(test)].reset_index(drop=True)
            for label,entry in archive.items():
                cols=tuple(entry["columns"])
                if label=="CB-08":
                    assert list(cols)==p4.b.RAW_BASE
                    c=p4.b.tune(tr,"ridge",list(cols),list(GRID),mode)
                    p,logs=p4.b.normalize(vol,p4.b.fit_predict(tr,vol,"ridge",list(cols),c),"sigmoid")
                else:
                    c=entry["fixed_C"]
                    _,logs,_,_=engine.eval(train,test,cols,c)
                    p=np.exp(logs)
                result=p4.b.metrics(vol,p,logs).iloc[0].to_dict()
                result.pop("champion")
                rows.append(dict(**result,model=label,source_model=entry["source_model"],validation=mode,C=c))
                predictions.append(vol[KEY].assign(model=label,validation=mode,probability=p))
    out=pd.DataFrame(rows).merge(target.rename(columns={"model":"source_model","log_loss":"archived_loss"}),
                                 on=["source_model","validation","season"],validate="one_to_one")
    out["difference"]=out.log_loss-out.archived_loss
    assert len(out)==192 and out.difference.abs().max()<1e-9
    shown=out.groupby(["model","validation","source_model"],as_index=False).agg(
        n=("season","size"),log_loss=("log_loss","mean"),brier=("brier","mean"),top1=("top1","sum"),
        top5=("top5","sum"),top10=("top10","sum"),mean_rank=("rank","mean"),
        max_abs_difference=("difference",lambda x:x.abs().max()))
    output(OUT/"reference_reproduction.csv",shown)
    output(PRIVATE/"reference_predictions.csv",pd.concat(predictions,ignore_index=True))
    write_json(OUT/"reference_validation.json",dict(comparisons=len(out),maximum_discrepancy=float(out.difference.abs().max()),
                                                    tolerance=1e-9,pass_within_tolerance=True,portfolio=archive))


if __name__=="__main__":
    main()
