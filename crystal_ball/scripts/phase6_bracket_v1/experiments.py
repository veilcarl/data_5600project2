"""Frozen championship screens and nested selection with fold-local path construction."""
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.special import log_expit, logsumexp
from sklearn.model_selection import GroupKFold

from phase6 import CB, GRID, HERE, KEY, OLD_PRIVATE, OUT, P5_PREDICTORS, PRIVATE, STAGES, YEARS, check_field, h, js, load, output, read, write_json
from evaluate import choose, fill_scale, outer, paired_outputs
from bracket import Bracket, Node, assert_probabilities, graph_data
from inventory import CASE_YEARS
from pairwise import NO_CONTEST, Pairwise, compare, pair_scope, results
from paths import STRENGTH, strengths


def inner_folds(train,mode,season_array):
    if mode=="forward":
        for y in train[-3:]:
            yield tuple(t for t in train if t<y),(y,)
    else:
        groups=season_array[np.isin(season_array,train)]
        for a,z in GroupKFold(n_splits=4).split(groups,groups=groups):
            yield tuple(sorted(set(groups[a]))),tuple(sorted(set(groups[z])))


def resolve_columns(columns):
    return tuple(dict.fromkeys([*columns,*(["ap_ranked"] if "ap_poll_week6" in columns else [])]))


class Championship:
    def __init__(self,data,pairs,specs,p4):
        self.data=data
        self.pairs=pairs
        self.specs=specs
        self.p4=p4
        self.years=data.season.to_numpy()
        self.y=data.y.to_numpy()
        self.by_season={y:np.flatnonzero(self.years==y) for y in YEARS}
        self.columns={c:data[c].to_numpy(float) for c in data if c not in set(KEY)|{"team"}}
        self.contexts=set()

    def indices(self,years):
        return np.concatenate([self.by_season[y] for y in years])

    def dynamic(self,field,year,train,mode):
        k,name=field[2:].split("_",1)
        return self.pairs.features(k,year,train,mode)[name].to_numpy()

    @lru_cache(maxsize=12000)
    def column(self,field,train,test,mode):
        if field.startswith("x_"):
            k=field[2:].split("_",1)[0]
            self.contexts.add((mode,train,test,k))
            assert not set(train)&set(test)
            assert mode=="loso" or max(train)<min(test)
            a=np.concatenate([self.dynamic(field,y,train,mode) for y in train])
            z=np.concatenate([self.dynamic(field,y,train,mode) for y in test])
        else:
            v=self.columns[field]
            a,z=v[self.indices(train)],v[self.indices(test)]
        return a,z

    @lru_cache(maxsize=12000)
    def ridge(self,train,test,columns,C,mode):
        assert not set(train)&set(test)
        assert mode=="loso" or max(train)<min(test)
        fields=resolve_columns(columns)
        values=[self.column(f,train,test,mode) for f in fields]
        a,z=fill_scale(np.column_stack([v[0] for v in values]),np.column_stack([v[1] for v in values]),"median")
        ai,zi=self.indices(train),self.indices(test)
        beta=self.p4.ridge(np.column_stack([np.ones(len(a)),a]),self.y[ai],C)
        l=log_expit(np.column_stack([np.ones(len(z)),z])@beta)
        for year in test:
            mask=self.years[zi]==year
            l[mask]-=logsumexp(l[mask])
        return l,("intercept",*fields),beta

    def direct(self,kind,train,y,mode,learned):
        if kind=="coin":
            n=len(self.pairs.graphs[y][0].teams)
            return self.pairs.graphs[y][0].propagate(np.zeros(n),0,False)[0][:,-1]
        if learned:
            return self.pairs.features(kind,y,train,mode).direct_champ.to_numpy()
        return self.pairs.probabilities(kind,y,STRENGTH[kind][2]).direct_champ.to_numpy()

    def predict(self,name,train,y,mode,C=.3):
        spec=self.specs[name]
        kind=spec["kind"]
        test=(y,)
        if kind=="B12":
            t=self.data.iloc[self.indices(train)]
            z=self.data.iloc[self.by_season[y]]
            cols=spec["columns"]
            C=self.p4.b.tune(t,"ridge",cols,list(GRID),mode)
            p,_=self.p4.b.normalize(z,self.p4.b.fit_predict(t,z,"ridge",cols,C),"sigmoid")
            pipe=self.p4.b.model("ridge",cols,C).fit(t,t.y)
            clf=pipe[-1]
            return p,("intercept",*cols),np.r_[clf.intercept_,clf.coef_.ravel()],C
        if kind in {"direct_fixed","direct_learned","coin"}:
            p=self.direct(spec["strength"] or "coin",train,y,mode,kind=="direct_learned")
            return p,(),(),None
        logs,fs,beta=self.ridge(train,test,tuple(spec["columns"]),C,mode)
        p=np.exp(logs)
        if kind=="blend":
            w=spec["weight"]
            p=(1-w)*p+w*self.direct(spec["strength"],train,y,mode,True)
        return p,fs,beta,C

    def choose(self,train,mode,pool):
        splits=list(inner_folds(train,mode,self.years))
        all_scores=[]
        for name in pool:
            cols=tuple(self.specs[name]["columns"])
            size=len(resolve_columns(cols))
            for C in GRID:
                losses=[]
                for a,z in splits:
                    assert set(a)|set(z)<=set(train) and not set(a)&set(z)
                    if mode=="forward":
                        assert max(a)<min(z)
                    l,_,_=self.ridge(a,z,cols,C,mode)
                    losses.extend(-l[self.y[self.indices(z)]==1])
                all_scores.append((float(np.mean(losses)),size,C,name))
        return choose(all_scores,.05),max(z[-1] for _,z in splits)


def round_scores(pairs,target):
    scores=[]
    guard=tuple(y for y in YEARS if np.isfinite(pairs.vectors[y]["rank7"]).all())
    for scope,ys,warmup in (("full",YEARS,8),("guard_matched",guard,8)):
        kinds=("seed","em","strict","rank") if scope=="full" else ("rank","rank7")
        for mode in ("loso","forward"):
            for train,(y,) in outer(ys,mode,warmup):
                g=pairs.graphs[y][0]
                actual=target[target.season.eq(y)]
                for k in kinds:
                    arms=[("fixed",STRENGTH[k][2])]
                    if k!="seed":
                        arms.append(("learned",pairs.slope(k,y,pair_scope(train,y,mode),mode)))
                    for arm,slope in arms:
                        prob=pairs.probabilities(k,y,slope)
                        for stage in STAGES:
                            p=prob[stage].to_numpy()
                            logp=np.clip(p,1e-15,1-1e-15)
                            truth=actual[stage].astype(int).to_numpy()
                            loss=-(truth*np.log(logp)+(1-truth)*np.log1p(-logp))
                            mask=np.ones(len(p),dtype=bool)
                            if y==NO_CONTEST[0] and stage=="r32":
                                mask[[g.index[t] for t in NO_CONTEST[1:]]]=False
                            scores.append(dict(window=scope,validation=mode,season=y,strength=k,arm=arm,stage=stage,
                                n=len(p),brier=np.mean((p-truth)**2),binary_log_loss=loss.mean(),probability_mass=p.sum(),
                                actual_advancers=truth.sum(),no_contest_excluded=int((~mask).sum()),
                                brier_without_admin=np.mean((p[mask]-truth[mask])**2),
                                log_loss_without_admin=loss[mask].mean()))
    per=pd.DataFrame(scores)
    summary=per.groupby(["window","validation","strength","arm","stage"],as_index=False).agg(
        seasons=("season","size"),binary_log_loss=("binary_log_loss","mean"),brier=("brier","mean"),
        brier_without_admin=("brier_without_admin","mean"),log_loss_without_admin=("log_loss_without_admin","mean"),
        no_contest_excluded=("no_contest_excluded","sum"))
    return per,summary


def simulations(graphs,vectors):
    hand=Bracket(("a","b","c","d"),(Node("s1",0,"a","b"),Node("s2",0,"c","d"),Node("final",1,"s1","s2")))
    p=hand.propagate([np.log(3),0,0,0],1)[0][:,-1]
    np.testing.assert_allclose(p,[.5625,.125,.15625,.15625],atol=1e-14)
    rows=[]
    for tag,g,values,slope in [("hand_four",hand,[np.log(3),0,0,0],1)]+[
            (str(y),graphs[y][0],vectors[y]["em"],.09) for y in CASE_YEARS]:
        values=np.asarray(values)
        draws=50000
        p=g.propagate(values,slope)[0][:,-1]
        mc=g.simulation(values,slope,draws)
        err=np.abs(p-mc)
        lim=6*np.sqrt(p*(1-p)/draws)+1/draws
        assert (err<=lim).all()
        rows.append(dict(case=tag,draws=draws,seed=56006,max_abs_champ_difference=err.max(),
                         mean_abs_champ_difference=err.mean(),passed=True))
    return pd.DataFrame(rows)


def main():
    inv_path=OUT/"frozen_inventory.json"
    inv=js(inv_path)
    assert inv["inventory_source_sha256"]==h(HERE/"inventory.py")
    assert inv["phase6_outcomes_opened"] is False
    assert inv["path_sha256"]==h(PRIVATE/"fixed_path_predictors.csv")
    assert inv["pred_sha256"]==h(P5_PREDICTORS)
    assert js(OUT/"reference_validation.json")["pass_within_tolerance"]
    pred=read(P5_PREDICTORS)
    check_field(pred)
    path=read(PRIVATE/"fixed_path_predictors.csv")
    assert pred[KEY].equals(path[KEY]) and not set(pred).intersection(path).difference(KEY)
    seven=read(OLD_PRIVATE/"massey_top_five_followup.csv",KEY+["massey_bal7_top_5_share"]).rename(
              columns={"massey_bal7_top_5_share":"rank7_top_5_share"})
    graphs=graph_data()
    vectors=strengths(pred)
    game,target=results(graphs)
    labels=read(OLD_PRIVATE/"evaluation_labels.csv")
    assert pred[KEY].equals(labels[KEY])
    combined=pred.merge(path,on=KEY,validate="one_to_one").merge(seven,on=KEY,validate="one_to_one").merge(
             labels,on=KEY,validate="one_to_one").copy()
    combined["team"]=combined.team_id.astype(str)
    pair=Pairwise(graphs,vectors,game)
    p4=load(CB/"scripts/04_predictor_experiments.py","phase6_championship_solver")
    model=Championship(combined,pair,inv["specs"],p4)
    ps,pa,pc=compare(pair,outer)
    output(OUT/"pairwise_by_season.csv",ps)
    output(OUT/"pairwise_leaderboard.csv",pa)
    output(OUT/"pairwise_calibration.csv",pc)
    seasonal_round,avg_round=round_scores(pair,target)
    output(OUT/"round_scores_by_season.csv",seasonal_round)
    output(OUT/"round_advancement_leaderboard.csv",avg_round)
    output(OUT/"simulation_validation.csv",simulations(graphs,vectors))
    scored,coeffs,choices,denoms,fit_predictions=[],[],[],[],[]
    keep={"CB-01","CB-05","CB-07","CB-01_crossfit_em","CB-05_crossfit_em","CB-07_crossfit_strict",
          "direct_fixed_em","direct_learned_em","direct_learned_strict","direct_fixed_seed","direct_learned_rank"}

    def record(report_name,candidate,spec,train,y,mode,C):
        p,encoded,beta,C=model.predict(candidate,train,y,mode,C)
        n=65 if y<=2010 else 68
        assert len(p)==n and (p>0).all()
        error=abs(p.sum()-1.)
        assert error<1e-12
        hold=combined.iloc[model.by_season[y]].reset_index(drop=True)
        m=p4.b.metrics(hold,p,np.log(p)).iloc[0].to_dict()
        m.pop("champion")
        scored.append(dict(model=report_name,validation=mode,category=spec["category"],
                 reference=spec["reference"],window=spec["window"],selected_model=candidate,C=C,**m))
        denoms.append(dict(model=report_name,validation=mode,season=y,entrants=n,probability_mass=p.sum(),abs_error=error))
        coeffs.extend(dict(model=report_name,validation=mode,season=y,feature=f,coefficient=v,C=C)
                      for f,v in zip(encoded,beta,strict=True))
        if report_name in keep and y in CASE_YEARS:
            fit_predictions.append(hold[KEY].assign(probability=p,model=report_name,validation=mode))

    for name,window in inv["windows"].items():
        ys=tuple(window["years"])
        by_window={k:s for k,s in inv["specs"].items() if s["window"]==name}
        for mode in ("loso","forward"):
            for tr,(y,) in outer(ys,mode,window["warmup"]):
                for n,s in by_window.items():
                    record(n,n,s,tr,y,mode,.3)
                if name=="full":
                    for pool,members in inv["pools"].items():
                        results_,latest=model.choose(tr,mode,members)
                        for policy,t in zip(("minimum","conservative"),results_,strict=True):
                            loss,size,c,n=t
                            report=f"nested_{pool}_{policy}"
                            ref={"academic":"CB-01","macfax_strength":"CB-05","strict":"CB-07"}[pool]
                            spec=dict(window="full",reference=ref,category="nested")
                            record(report,n,spec,tr,y,mode,c)
                            choices.append(dict(model=report,validation=mode,season=y,selected_spec=n,C=c,
                             predictors="|".join(inv["specs"][n]["columns"]),encoded=size,inner_loss=loss,
                             inner_minimum=results_[0][0],latest_inner_validation_year=latest,
                             training_seasons="|".join(map(str,tr))))
                print(name,mode,y,flush=True)
    s=pd.DataFrame(scored)
    assert not s.duplicated(["model","validation","season"]).any()
    paired,board=paired_outputs(s)
    ref=read(OUT/"reference_reproduction.csv")
    replay=s[s.model.isin(ref.model)].groupby(["model","validation"],as_index=False).log_loss.mean()
    np.testing.assert_allclose(ref.sort_values(["model","validation"]).log_loss,
                               replay.sort_values(["model","validation"]).log_loss,rtol=0,atol=1e-10)
    output(OUT/"championship_leaderboard.csv",board)
    output(OUT/"season_paired_differences.csv",paired)
    output(OUT/"deterministic_leaderboard.csv",board[board.category.isin(["deterministic","counterfactual","compact"])])
    output(OUT/"probability_weighted_leaderboard.csv",board[board.category.isin(["probability_weighted","crossfit","direct","blend"])])
    output(OUT/"nested_leaderboard.csv",board[board.category.eq("nested")])
    output(OUT/"nested_fold_choices.csv",pd.DataFrame(choices))
    output(OUT/"ablation_and_sensitivity.csv",board[board.category.eq("ablation")|board.window.ne("full")])
    output(OUT/"season_uncertainty.csv",board[["model","validation","window","reference","seasons","mean_log_loss_delta","delta_lo","delta_hi"]])
    coef=pd.DataFrame(coeffs)
    c=coef.groupby(["model","validation","feature"],as_index=False).agg(
         folds_present=("season","size"),mean=("coefficient","mean"),std=("coefficient","std"),
         minimum=("coefficient","min"),maximum=("coefficient","max"),
         positive_folds=("coefficient",lambda s:(s>1e-12).sum()),negative_folds=("coefficient",lambda s:(s< -1e-12).sum()))
    output(OUT/"coefficient_stability.csv",c)
    output(PRIVATE/"fold_coefficients.csv",coef)
    output(PRIVATE/"championship_probability_checks.csv",pd.DataFrame(denoms))
    output(PRIVATE/"case_oof_probabilities.csv",pd.concat(fit_predictions,ignore_index=True))
    output(PRIVATE/"fold_pairwise_fit_scopes.csv",pd.DataFrame(pair.audit.values()).sort_values(["strength","season","validation","train_years"]))
    contexts=[dict(mode=mode,kind=k,train="|".join(map(str,tr)),test="|".join(map(str,te)))
              for mode,tr,te,k in sorted(model.contexts)]
    output(PRIVATE/"downstream_fit_contexts.csv",pd.DataFrame(contexts))
    write_json(OUT/"evaluation_manifest.json",dict(inventory_sha256=h(inv_path),competitive_games=int((~game.administrative).sum()),
         administrative_advances=int(game.administrative.sum()),reserved_outcome_rows_parsed=0,
         candidate_comparisons=len(s),pairwise_fit_scopes=len(pair.audit),downstream_contexts=len(contexts),
         validation_probability_max_abs_error=max(d["abs_error"] for d in denoms),
         nested_outer_choices=len(choices),seasons=list(YEARS),season_bootstrap_draws=5000,
         no_actual_future_opponents_in_features=True,permitted_fallback="Fixed predeclared slope when fewer than two eligible fitting years."))


if __name__=="__main__":
    main()
