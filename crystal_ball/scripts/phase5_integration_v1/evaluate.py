"""Evaluate the frozen, development-only candidate inventory with full fields."""
from functools import lru_cache
import json
import warnings

import numpy as np
import pandas as pd
from scipy.special import logsumexp

from settings import APFREE, CB, GRID, KEY, LEAD, OUT, RAW, YEARS, check_field, h, load, output, read, read_labels, write_json

MAIN_REF=dict(academic=LEAD,ap_free=APFREE,macfax_only=APFREE,
              balanced_consensus=LEAD,strict_snapshot="snap_C_core")
METRICS=["log_loss","brier","rank","top1","top5","top10"]


def outer(years,mode,warmup):
    if mode=="loso":
        return [(tuple(t for t in years if t!=y),(y,)) for y in years]
    return [(tuple(t for t in years if t<y),(y,)) for y in years[warmup:]]


def choose(scored,tolerance):
    best=min(scored)
    near=min((r for r in scored if r[0]<=best[0]+tolerance),key=lambda r:(r[1],r[2],r[0],r[3]))
    return best,near


def fill_scale(a,z,strategy):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore",RuntimeWarning)
        fill = (np.nanmedian if strategy=="median" else np.nanmean)(a,axis=0)
    fill=np.nan_to_num(fill,nan=0.0)
    a=np.where(np.isfinite(a),a,fill)
    z=np.where(np.isfinite(z),z,fill)
    center=a.mean(axis=0)
    sd=a.std(axis=0)
    sd[sd<1e-12]=1.0
    return (a-center)/sd,(z-center)/sd


def engine_class(p4):
    class Engine(p4.E):
        def __init__(self,frame,columns,rule):
            self.d=frame.copy()
            self.cols=list(columns)
            self.num=frame[self.cols].to_numpy(float)
            self.year=frame.season.to_numpy()
            self.y=frame.y.to_numpy(float)
            self.rule=rule

        @lru_cache(maxsize=256)
        def pre(self,tr,te):
            assert tr and te and not set(tr)&set(te)
            ai=np.flatnonzero(np.isin(self.year,tr))
            zi=np.flatnonzero(np.isin(self.year,te))
            a,z=fill_scale(self.num[ai],self.num[zi],self.rule)
            return ai,zi,np.column_stack([np.ones(len(ai)),a]),np.column_stack([np.ones(len(zi)),z]),np.array([],dtype=str)
    return Engine


def paired_outputs(scores):
    keys=["reference","window","validation","season"]
    ref=scores[["model","window","validation","season",*METRICS]].rename(columns={"model":"reference",
             **{m:f"reference_{m}" for m in METRICS}})
    pairs=scores.merge(ref,on=keys,how="left",validate="many_to_one")
    assert pairs.reference_log_loss.notna().all()
    for m in METRICS:
        pairs[f"delta_{m}"]=pairs[m]-pairs[f"reference_{m}"]
    pairs["improved"]=pairs.delta_log_loss.lt(-1e-10)
    a=[]
    rng=np.random.default_rng(56005)
    for (model,type_,ref,window,mode),frame in pairs.groupby(["model","category","reference","window","validation"],sort=True):
        z=frame.delta_log_loss.to_numpy()
        boot=rng.choice(z,size=(5000,len(z)),replace=True).mean(axis=1)
        row=dict(model=model,category=type_,reference=ref,window=window,validation=mode,seasons=len(z),
            log_loss=frame.log_loss.mean(),brier=frame.brier.mean(),mean_champion_rank=frame["rank"].mean(),
            top1=frame.top1.sum(),top5=frame.top5.sum(),top10=frame.top10.sum(),mean_log_loss_delta=z.mean(),
            median_log_loss_delta=np.median(z),seasons_improved=int(frame.improved.sum()),
            delta_lo=float(np.quantile(boot,.025)),delta_hi=float(np.quantile(boot,.975)))
        a.append(row)
    return pairs,pd.DataFrame(a).sort_values(["validation","window","log_loss","model"])


def main():
    mf=OUT/"frozen_inventory.json"
    inv=json.loads(mf.read_text())
    pred=RAW/"development_predictors.csv"
    assert h(pred)==inv["predictors_sha256"] and h(OUT/"feature_dictionary.csv")==inv["dictionary_sha256"]
    assert h(CB/"scripts/phase5_integration_v1/inventory.py")==inv["inventory_source_sha256"]
    assert json.loads((OUT/"benchmark_validation.json").read_text())["pass_within_tolerance"]
    assert inv["ridge_grid"]==list(GRID) and not inv["labels_loaded"]
    x=read(pred)
    check_field(x)
    y=read_labels(x[KEY])
    output(RAW/"evaluation_labels.csv",y)
    data=x.merge(y,on=KEY,validate="one_to_one")
    data["team"]=data.team_id.astype(str)
    p4=load(CB/"scripts/04_predictor_experiments.py","phase5f_fit_reference")
    Engine=engine_class(p4)
    eng={k:Engine(data,[c for c in x if c not in KEY],k) for k in ("median","mean")}
    specs=inv["specs"]
    record,coefs,choices,predictions,checks=[],[],[],[],[]
    reference_cost=sum(len(v) for v in inv["nested_pools"].values())
    assert reference_cost
    prediction_sets={LEAD,APFREE,"snap_A_core","snap_B_core","snap_C_core",
                     "snap_A_trap","snap_B_trap","snap_C_trap","uniform",
                     "full_family_stress","kill_base_P05"}
    support=[]

    def run_one(name, spec, tr, te, C, mode, selected=None):
        ex=eng[spec["preprocess"]]
        cols=tuple(spec["columns"])
        _, logs, fields, beta=ex.eval(tr,te,cols,C)
        hold=data[data.season.isin(te)].reset_index(drop=True)
        assert len(hold)==(65 if te[0]<=2010 else 68) and hold.y.sum()==1
        p=np.exp(logs)
        error=abs(float(p.sum())-1.)
        assert error<1e-12
        result=p4.b.metrics(hold,p,logs).iloc[0].to_dict()
        result.pop("champion")
        s=dict(model=name,selected_model=selected or name,feature_count=len(fields)-1,season=te[0],
               training_seasons=len(tr),category=spec["category"],reference=spec["reference"],window=spec["window"],
               validation=mode,C=C,preprocessing=spec["preprocess"],**{key:result[key] for key in METRICS})
        record.append(s)
        checks.append(dict(model=name,validation=mode,season=te[0],entrants=len(hold),probability_sum=float(p.sum()),
                           probability_sum_error=error))
        if name in prediction_sets or spec["category"]=="nested":
            predictions.extend(dict(model=name,validation=mode,season=te[0],team_id=int(tid),probability=float(p0))
                               for tid,p0 in zip(hold.team_id,p,strict=True))
        coefs.extend(dict(model=name,validation=mode,season=te[0],feature=f,coefficient=float(v),selected_model=selected or name)
                     for f,v in zip(fields,beta,strict=True))

    for window,years in inv["windows"].items():
        window_years=tuple(years)
        warmup=inv["forward_minimum_years"]["full" if window=="full" else "restricted"]
        scope={name:r for name,r in specs.items() if r["window"]==window}
        for mode in ("loso","forward"):
            for tr,te in outer(window_years,mode,warmup):
                if mode=="forward":
                    assert max(tr)<min(te)
                for name,spec in scope.items():
                    run_one(name,spec,tr,te,inv["fixed_penalty"],mode)
                if window=="full":
                    inner=eng["median"].splits(tr,mode,True)
                    if mode=="forward":
                        assert all(max(a)<min(z)<te[0] for a,z in inner)
                    union=sorted(set(n for pool in inv["nested_pools"].values() for n in pool))
                    cost={}
                    for name in union:
                        spec=scope[name]
                        cols=tuple(spec["columns"])
                        for C in GRID:
                            score=eng["median"].score(tr,mode,cols,C)
                            cost[name,C]=score
                    for tag,pool in inv["nested_pools"].items():
                        scored=[(cost[name,c],len(scope[name]["columns"])+("ap_poll_week6" in scope[name]["columns"]),
                                 c,name) for name in pool for c in GRID]
                        best,near=choose(scored,inv["conservative_tolerance"])
                        for rule,(val,count,C,name) in (("min",best),("conservative",near)):
                            alias=f"nested_{tag}_{rule}"
                            choices.append(dict(validation=mode,season=te[0],pool=tag,rule=rule,model=alias,
                                selected_spec=name,predictors="|".join(scope[name]["columns"]),encoded_predictor_count=count,
                                C=C,inner_log_loss=val,inner_minimum=best[0],candidate_penalty_pairs=len(scored),
                                latest_inner_test_season=max(max(z) for a,z in inner),
                                outer_training_years="|".join(map(str,tr))))
                            run_one(alias,scope[name]|dict(category="nested",reference=MAIN_REF[tag]),tr,te,C,mode,name)
                print(window,mode,te[0],len(scope),flush=True)
            for e in eng.values():
                e.eval.cache_clear()
                e.pre.cache_clear()
    scores=pd.DataFrame(record)
    assert not scores.duplicated(["model","window","validation","season"]).any()
    paired,board=paired_outputs(scores)
    lead=board[board.model.eq(LEAD)].set_index("validation")
    previous=read(OUT/"benchmark_reproduction.csv").query("model == @LEAD").set_index("validation")
    np.testing.assert_allclose(lead.loc[previous.index].log_loss,previous.log_loss,atol=1e-10,rtol=0)
    output(OUT/"fixed_leaderboard.csv",board[~board.category.eq("nested")])
    output(OUT/"nested_leaderboard.csv",board[board.category.eq("nested")])
    output(OUT/"season_paired_differences.csv",paired)
    output(OUT/"nested_fold_choices.csv",pd.DataFrame(choices))
    output(OUT/"ablation_leaderboard.csv",board[board.category.isin(["ablation","ablation_reference"])])
    output(OUT/"snapshot_comparison.csv",board[board.category.eq("snapshot")])
    output(OUT/"restricted_window_results.csv",board[board.window.ne("full")])
    output(OUT/"missingness_and_imputation.csv",board[board.category.isin(["control","kill_control","imputation_sensitivity"])])
    output(OUT/"season_uncertainty.csv",board[["model","window","validation","reference","seasons","mean_log_loss_delta","delta_lo","delta_hi"]])
    coeff=pd.DataFrame(coefs)
    output(RAW/"fold_coefficients.csv",coeff)
    coef=coeff.groupby(["model","validation","feature"],as_index=False).agg(
        folds_present=("season","size"),mean=("coefficient","mean"),std=("coefficient","std"),
        minimum=("coefficient","min"),maximum=("coefficient","max"),
        positive_folds=("coefficient",lambda x:(x>1e-12).sum()),
        negative_folds=("coefficient",lambda x:(x< -1e-12).sum()))
    coef["outer_folds_total"]=[scores.loc[scores.model.eq(m)&scores.validation.eq(v),"season"].nunique()
                               for m,v in zip(coef.model,coef.validation,strict=True)]
    output(OUT/"coefficient_stability.csv",coef)
    output(RAW/"selected_oof_probabilities.csv",pd.DataFrame(predictions))
    output(RAW/"probability_denominator_checks.csv",pd.DataFrame(checks))
    write_json(OUT/"evaluation_manifest.json",dict(
       inventory_sha256=h(mf),labels_sha256=h(RAW/"evaluation_labels.csv"),comparisons=len(scores),
       denominator_checks=len(checks),max_probability_sum_error=max(r["probability_sum_error"] for r in checks),
       nested_decisions=len(choices),season_bootstrap_draws=5000,q025_q975=True,grid=GRID,
       folds="LOSO uses grouped four-fold inner validation. Forward uses the last three earlier inner seasons.",
       intercept_and_solver="Existing Newton ridge and normalized sigmoid. Median and mean imputation estimated inside each fold.",
       exact_reproduced_leading=True,reserved_outcomes_used=False,no_external_scoring_acquisition=True))


if __name__ == "__main__":
    main()
