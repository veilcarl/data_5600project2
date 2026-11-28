"""Deterministic and probability-weighted predictors from potential bracket routes."""
import itertools

import numpy as np
import pandas as pd

from bracket import assert_probabilities, graph_data
from phase6 import KEY, OUT, P5_PREDICTORS, PRIVATE, STAGES, YEARS, h, output, read, verify_inputs, write_json

STRENGTH = {
    "seed": ("tournament_seed", True, 1.65),
    "em": ("adj_em", False, .09),
    "strict": ("snapC_adj_em", False, .09),
    "rank": ("massey_bal_median", True, .85),
    "rank7": ("massey_bal7_median", True, .85),
}
ROUNDS=("playin","r64_game","r32_game","s16_game","e8_game","sf_game","final_game")


def strengths(pred):
    result={}
    for season,team in pred.groupby("season",sort=True):
        team=team.sort_values("team_id")
        result[season]={name:(-np.log(team[col].to_numpy(float)) if invert else team[col].to_numpy(float))
                        for name,(col,invert,slope) in STRENGTH.items()}
    return result


def deterministic(g,team,score):
    out={}
    top=np.sort(score)[-10]
    reg=team.region.to_numpy()
    for i,k in enumerate(g.teams):
        row={}
        route={n.stage:g.leaves[sibling] for n,sibling in g.route(k)}
        for r,tag in enumerate(ROUNDS):
            opp=route.get(r)
            if opp is not None:
                assert i not in opp
            row[tag+"_mean"]=float(score[opp].mean()) if opp is not None else np.nan
            row[tag+"_max"]=float(score[opp].max()) if opp is not None else np.nan
        my_region=score[(reg==reg[i]) & (np.arange(len(reg))!=i)]
        rivals=[score[reg==r].mean() for r in sorted(set(reg)-{reg[i]})]
        row.update(first_relative=row["r64_game_mean"]-score[i],region_mean=my_region.mean(),
                   region_top4=np.sort(my_region)[-4:].mean(),region_top8=np.sort(my_region)[-8:].mean(),
                   region_elite=(my_region>=top).sum(),opposite_half=row["e8_game_mean"],
                   semifinal_region=row["sf_game_mean"],regional_difficulty=my_region.mean()-np.mean(rivals),
                   main_path_mean=np.mean([row[r+"_mean"] for r in ROUNDS[1:]]),
                   main_path_peak=max(row[r+"_max"] for r in ROUNDS[1:]))
        row["main_path_relative"]=row["main_path_mean"]-score[i]
        row["region_with_self"]=score[reg==reg[i]].mean()
        row["own_strength"]=score[i]
        out[k]=row
    return out


def weighted(g,score,slope):
    prob,conditional,opp,elite=g.propagate(score,slope)
    assert_probabilities(prob)
    main=opp[:,1:]
    play=opp[:,0].copy()
    path={
        "first_relative":main[:,0]-score,
        "burden":main.mean(axis=1),
        "burden_relative":main.mean(axis=1)-score,
        "expected_cumulative_strength":np.sum(main*prob[:,:-1],axis=1),
        "expected_elite":np.sum(elite[:,1:]*prob[:,:-1],axis=1)+np.nan_to_num(elite[:,0]),
        "log_champ":np.log(prob[:,-1]),
        "first_sv":conditional[:,1],
        "regional_survival":prob[:,4]/prob[:,0],
        "regional_relative":np.log(prob[:,4]/prob[:,0])-np.log(conditional[:,1:].mean(axis=0)[:4]).sum(),
        "playin_conditional_win":conditional[:,0],
        "playin_opp":play,
        "direct_champ":prob[:,-1],
    }
    for r,tag in enumerate(STAGES):
        path[tag]=prob[:,r]
    for r,tag in enumerate(ROUNDS[1:],start=1):
        path["opp_"+tag]=opp[:,r]
        path["relative_"+tag]=opp[:,r]-score
        path["survive_"+tag]=conditional[:,r]
    return pd.DataFrame(path)


def swaps(g,team,score,slope):
    """Fixed-slope single transpositions with the same seed and play-in status."""
    base=g.propagate(score,slope,False)[0][:,-1]
    options={i:[] for i in range(len(score))}
    play=team.play_in_slot.fillna("").tolist()
    for positions in team.groupby(["seed",team.play_in_slot.notna()]).indices.values():
        for i,j in itertools.combinations(positions,2):
            if play[i] and play[i]==play[j]:
                continue
            x=score.copy()
            x[[i,j]]=x[[j,i]]
            p=g.propagate(x,slope,False)[0][:,-1]
            options[i].append(p[j])
            options[j].append(p[i])
    ave=np.array([np.mean(v) if v else np.nan for v in options.values()])
    return pd.DataFrame(dict(cf_em_mean_champ=ave,cf_em_actual_champ=base,
                cf_em_log_advantage=np.log(base)-np.log(ave),
                cf_em_options=[len(v) for v in options.values()]))


def build():
    verify_inputs()
    graphs=graph_data(validate=True)
    pred=read(P5_PREDICTORS)
    vectors=strengths(pred)
    dfs=[]
    audit=[]
    formulas={}
    weighted_desc={
        "first_relative":"Expected first main-game opponent strength minus own",
        "burden":"Mean opponent strength across the six main rounds, conditional each round",
        "burden_relative":"Mean conditional opponent strength minus own",
        "expected_cumulative_strength":"Sum of conditional opponent strength weighted by each round reach probability",
        "expected_elite":"Sum of encounter probabilities for entrants at or above the tenth strength order statistic, including play-ins",
        "log_champ":"Natural log of exact unconditional championship probability",
        "first_sv":"First main-game survival conditional on reaching it",
        "regional_survival":"Probability of winning region conditional on reaching the main field",
        "regional_relative":"Log regional survival versus product of field-average conditional survival at the first four main rounds",
        "playin_conditional_win":"Probability of winning the play-in, structurally absent otherwise",
        "playin_opp":"Play-in opponent strength, structurally absent otherwise",
        "direct_champ":"Exact championship probability",
    }
    for y,(g,team,_) in graphs.items():
        frames=[team[KEY].copy()]
        for name,(_,_,slope) in STRENGTH.items():
            power=vectors[y][name]
            # A calendar guard with insufficient timely systems masks the entire edition.
            if not np.isfinite(power).all():
                assert name=="rank7" and y==2021 and np.isnan(power).all()
                continue
            d=pd.DataFrame.from_dict(deterministic(g,team,power),orient="index").reset_index(drop=True)
            w=weighted(g,power,slope)
            frames += [d.add_prefix(f"d_{name}_"),w.add_prefix(f"p_{name}_")]
            error=float(np.max(np.abs(w[list(STAGES)].sum().to_numpy()-[64,32,16,8,4,2,1])))
            audit.append(dict(season=y,strength=name,entrants=len(team),max_stage_mass_error=error,
                              nonincreasing=True,playin_count=team.play_in_slot.notna().sum()))
            for f in d:
                if f.endswith(("_game_mean","_game_max")) or f.startswith("playin_"):
                    formula="Mean or maximum strength of all feasible opponents in the stated sibling subtree"
                else:
                    formula=DET_DESC[f]
                formulas[f"d_{name}_{f}"]=("deterministic",name,formula)
            for f in w:
                if f in weighted_desc:
                    formula=weighted_desc[f]
                elif f in STAGES:
                    formula="Unconditional probability of reaching the stated round or winning the title"
                elif f.startswith("opp_"):
                    formula="Expected opponent strength conditional on reaching the named slot"
                elif f.startswith("relative_"):
                    formula="Expected opponent strength conditional on reaching the slot minus own strength"
                else:
                    formula="Conditional probability of beating the feasible opponents in the named slot"
                formulas[f"p_{name}_{f}"]=("fixed_probability",name,formula)
        coin=g.propagate(np.zeros(len(team)),0)[0]
        assert_probabilities(coin)
        structure=pd.DataFrame(dict(t_playin=team.play_in_slot.notna().astype(int),
                          t_log_coin=np.log(coin[:,-1]),
                          t_route_branching=[sum(len(g.leaves[sib]) for n,sib in g.route(k) if n.stage in (1,2,3,4)) for k in g.teams]))
        formulas.update(t_playin=("topology","none","Opening Round or First Four indicator"),
                        t_log_coin=("topology","none","Log exact probability with identical strengths"),
                        t_route_branching=("topology","none","Total possible distinct opponent leaves across the first four main rounds"))
        frames += [structure,swaps(g,team,vectors[y]["em"],STRENGTH["em"][2])]
        dfs.append(pd.concat(frames,axis=1))
    for f,formula in {
        "cf_em_mean_champ":"Mean fixed-efficiency championship probability across theoretical same-seed and same-play-in-status swaps",
        "cf_em_actual_champ":"Fixed-efficiency championship probability in the announced position",
        "cf_em_log_advantage":"Log actual probability minus log average alternative probability",
        "cf_em_options":"Number of distinct same-seed, same-play-in-status alternative positions excluding own play-in game",
    }.items():
        formulas[f]=("counterfactual","em",formula)
    data=pd.concat(dfs,ignore_index=True)
    assert data[KEY].equals(pred[KEY]) and not set(data)&{"y","champion","winner","f4"}
    output(PRIVATE/"fixed_path_predictors.csv",data)
    dictionary=[]
    coverage=[]
    for f,(family,name,formula) in sorted(formulas.items()):
        source=STRENGTH[name][0] if name in STRENGTH else "No strength input"
        timing={"seed":"announced","em":"stored legacy-date","strict":"strict end-time mask","rank":"four-day published-day proxy",
                "rank7":"seven-day published-day proxy","none":"announced" }[name]
        dictionary.append(dict(feature=f,family=family,strength=name,strength_input=source,
                               topology_source="independently corroborated or retrospective as per season",timing=timing,
                               formula=formula,observed=data[f].count(),structural_null=("playin" in f and f!="t_playin"),
                               notes=("Theoretical same-seed swaps do not impose NCAA placement rules" if family=="counterfactual" else
                                      "Structural play-in nulls, 2021 seven-day panel failure" if name=="rank7" else "Forecast only")))
        for y,s in data.groupby("season")[f]:
            coverage.append(dict(season=y,feature=f,family=family,strength=name,field=len(s),observed=s.count(),
                                 genuine_zero=s.eq(0).sum(),missing=s.isna().sum(),
                                 status="missing_timing_guard" if name=="rank7" and y==2021 else
                                    "structural_inapplicability" if "playin" in f and f!="t_playin" else
                                    "no_feasible_swap" if family=="counterfactual" and s.isna().any() else "complete"))
    for k in ("em","strict","rank","rank7"):
        for suffix,note in weighted_desc.items():
            f=f"x_{k}_{suffix}"
            dictionary.append(dict(feature=f,family="crossfit_probability",strength=k,strength_input=STRENGTH[k][0],
                       topology_source="same eligible bracket graph",timing="permissible pair training scopes only",
                       formula=note,observed=None,structural_null="playin" in suffix,
                       notes="Fold-specific. Direct prediction on the outer evaluation season; cross-fitted on training seasons."))
    output(OUT/"feature_dictionary.csv",pd.DataFrame(dictionary))
    output(OUT/"entrant_coverage.csv",pd.DataFrame(coverage))
    output(OUT/"bracket_probability_validation.csv",pd.DataFrame(audit))
    write_json(OUT/"path_feature_manifest.json",dict(rows=len(data),features=len(data.columns)-2,
        sha256=h(PRIVATE/"fixed_path_predictors.csv"),strengths=STRENGTH,
        forecasts_only=True,no_realized_opponents=True,counterfactual="Same announced seed line and play-in status; no geographic or conference constraints."))


DET_DESC={
 "first_relative":"First potential main-bracket opponent mean minus own strength",
 "region_mean":"Mean of all other regional entrants",
 "region_top4":"Mean of four strongest other regional entrants",
 "region_top8":"Mean of eight strongest other regional entrants",
 "region_elite":"Number of other regional entrants at or above field tenth strength order statistic",
 "opposite_half":"Mean opponent strength from the other half of the region",
 "semifinal_region":"Mean potential semifinal opponents in the paired region",
 "regional_difficulty":"Mean strength of plausible regional opponents minus average other-region means",
 "main_path_mean":"Equal-round mean of potential opponent means across the six main rounds",
 "main_path_peak":"Maximum potential opponent strength across the six main rounds",
 "main_path_relative":"Equal-round opponent mean minus entrant strength",
 "region_with_self":"All-entrant region mean, explicitly including focal strength",
 "own_strength":"Untransformed AdjEM or negative natural log of seed/rank as listed",
}


if __name__=="__main__":
    build()
