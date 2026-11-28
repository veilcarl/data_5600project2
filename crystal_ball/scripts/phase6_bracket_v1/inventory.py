"""Freeze all primary and sensitivity candidates before Phase 6 outcomes are parsed."""
from phase6 import GRID, GUARD_YEARS, OUT, P5_PREDICTORS, PRIVATE, RESTRICTED_YEARS, YEARS, h, js, portfolio, read, write_json, output
from pathlib import Path

import pandas as pd

BLEND=(.25,.50)
PAIR_MIN_YEARS=2
PAIR_RIDGE=1.
PAIR_UNITS={"em":10.,"strict":10.,"rank":1.,"rank7":1.}
CASE_YEARS=(2005,2006,2011,2019,2021)


def freeze():
    pred=read(P5_PREDICTORS)
    paths=read(PRIVATE/"fixed_path_predictors.csv")
    refs=portfolio()
    specs={}

    def add(name,cols=(),group="reference",ref="CB-01",model_type="ridge",strength=None,weight=None,pool="full"):
        fields=list(dict.fromkeys(cols))
        assert set(fields)<=set(pred)|set(paths)|{"rank7_top_5_share"}|{
            f"x_{k}_{t}" for k in PAIR_UNITS for t in ("burden","expected_elite","log_champ","regional_relative")}
        specs[name]=dict(columns=fields,category=group,reference=ref,kind=model_type,strength=strength,weight=weight,window=pool)

    for name,item in refs.items():
        add(name,item["columns"],ref=name,model_type="B12" if name=="CB-08" else "ridge")
    for k in ("seed","em","strict","rank"):
        ref={"seed":"CB-05","em":"CB-05","strict":"CB-07","rank":"CB-01"}[k]
        add(f"direct_fixed_{k}",group="direct",ref=ref,model_type="direct_fixed",strength=k)
        if k!="seed":
            add(f"direct_learned_{k}",group="direct",ref=f"direct_fixed_{k}",model_type="direct_learned",strength=k)
    add("topology_coin",group="ablation",ref="CB-05",model_type="coin")
    add("seed_only",["log_seed"],"ablation","CB-05")
    add("efficiency_only",["adj_em"],"ablation","CB-05")
    add("strict_efficiency_only",["snapC_adj_em"],"ablation","CB-07")
    add("seed_efficiency",["log_seed","adj_em"],"ablation","CB-05")
    add("seed_strict_efficiency",["log_seed","snapC_adj_em"],"ablation","CB-07")
    add("topology_only",["t_playin","t_route_branching"],"ablation","CB-05")
    add("seed_plus_structure",["log_seed","t_route_branching","t_playin"],"ablation","seed_only")
    add("path_only_em",["d_em_region_elite","d_em_main_path_mean"],"ablation","seed_efficiency")
    add("strength_and_path_em",["log_seed","adj_em","d_em_region_elite","d_em_main_path_mean"],"compact","seed_efficiency")
    add("strength_and_path_strict",["log_seed","snapC_adj_em","d_strict_region_elite","d_strict_main_path_mean"],"compact","seed_strict_efficiency")
    add("strength_and_swap_mean",["log_seed","adj_em","cf_em_mean_champ"],"ablation","seed_efficiency")
    add("strength_and_swap_advantage",["log_seed","adj_em","cf_em_log_advantage"],"counterfactual","seed_efficiency")
    for ref in refs:
        if ref=="CB-08":
            continue
        k="strict" if ref=="CB-07" else "rank" if ref=="CB-04" else "em"
        base=refs[ref]["columns"]
        add(f"{ref}_det_{k}",base+[f"d_{k}_{v}" for v in ("r64_game_mean","region_top4","semifinal_region")],"deterministic",ref)
        add(f"{ref}_weighted_{k}",base+[f"p_{k}_{v}" for v in ("burden","expected_elite")],"probability_weighted",ref)
        add(f"{ref}_crossfit_{k}",base+[f"x_{k}_log_champ"],"crossfit",ref)
    for ref,k in (("CB-01","em"),("CB-01","rank"),("CB-05","em"),("CB-07","strict")):
        base=refs[ref]["columns"]
        add(f"{ref}_joint_path_{k}",base+[f"d_{k}_region_elite",f"x_{k}_burden",f"x_{k}_log_champ"],"crossfit",ref)
        for w in BLEND:
            add(f"{ref}_blend_{k}_{int(100*w)}",base,"blend",ref,"blend",k,w)
    add("CB-01_seed_det",refs["CB-01"]["columns"]+["d_seed_region_top4","d_seed_r64_game_mean"],"deterministic","CB-01")
    add("CB-05_swap_advantage",refs["CB-05"]["columns"]+["cf_em_log_advantage"],"counterfactual","CB-05")
    for tag,years,base_names in (
         ("corroborated",RESTRICTED_YEARS,("CB-01","CB-05","CB-07","CB-01_det_em","CB-01_weighted_em","CB-01_crossfit_em","CB-05_crossfit_em","CB-07_crossfit_strict","direct_learned_em","direct_fixed_em")),
         ("guard7_matched",GUARD_YEARS,("CB-01","CB-04","CB-04_det_rank","CB-04_weighted_rank","CB-04_crossfit_rank","direct_learned_rank","direct_fixed_rank"))):
        for n in base_names:
            s=specs[n].copy()
            s["window"]=tag
            s["reference"]=tag+"/"+s["reference"] if s["reference"] in base_names else tag+"/CB-01"
            specs[tag+"/"+n]=s
    rank7base=[("rank7_top_5_share" if c=="massey_bal_top_5_share" else c) for c in refs["CB-04"]["columns"]]
    add("guard7_matched/CB-04_seven",rank7base,"guard_sensitivity","guard7_matched/CB-04",pool="guard7_matched")
    add("guard7_matched/CB-04_seven_det",rank7base+["d_rank7_r64_game_mean","d_rank7_region_top4","d_rank7_semifinal_region"],
        "guard_sensitivity","guard7_matched/CB-04_det_rank",pool="guard7_matched")
    add("guard7_matched/CB-04_seven_crossfit",rank7base+["x_rank7_log_champ"],
        "guard_sensitivity","guard7_matched/CB-04_crossfit_rank",pool="guard7_matched")
    add("guard7_matched/direct_learned_rank7",group="guard_sensitivity",ref="guard7_matched/direct_learned_rank",
        model_type="direct_learned",strength="rank7",pool="guard7_matched")
    add("guard7_matched/direct_fixed_rank7",group="guard_sensitivity",ref="guard7_matched/direct_fixed_rank",
        model_type="direct_fixed",strength="rank7",pool="guard7_matched")

    pools={
      "academic":["CB-01","CB-02","CB-03","CB-04","CB-06","CB-01_seed_det","CB-01_det_em","CB-01_weighted_em","CB-01_crossfit_em",
                  "CB-01_joint_path_em","CB-01_joint_path_rank","CB-04_crossfit_rank","CB-05"],
      "macfax_strength":["CB-05","seed_efficiency","strength_and_path_em","CB-05_det_em","CB-05_weighted_em",
                         "CB-05_crossfit_em","CB-05_joint_path_em","CB-05_swap_advantage"],
      "strict":["CB-07","seed_strict_efficiency","strength_and_path_strict","CB-07_det_strict","CB-07_weighted_strict",
                "CB-07_crossfit_strict","CB-07_joint_path_strict"],
    }
    p=js(OUT/"reference_validation.json")
    assert p["pass_within_tolerance"] and all(n in specs for v in pools.values() for n in v)
    assert all(spec["reference"] in specs for spec in specs.values())
    assert all("kill" not in c for spec in specs.values() for c in spec["columns"])
    windows=dict(full=dict(years=YEARS,warmup=8),
                 corroborated=dict(years=RESTRICTED_YEARS,warmup=5),
                 guard7_matched=dict(years=GUARD_YEARS,warmup=8))
    write_json(OUT/"frozen_inventory.json",dict(specs=specs,pools=pools,ridge_grid=GRID,windows=windows,
       conservative_tolerance=.05,pair_min_training_years=PAIR_MIN_YEARS,pair_ridge=PAIR_RIDGE,pair_units=PAIR_UNITS,
       fixed_blends=BLEND,case_years=CASE_YEARS,phase6_outcomes_opened=False,
       path_sha256=h(PRIVATE/"fixed_path_predictors.csv"),pred_sha256=h(P5_PREDICTORS),inventory_source_sha256=h(Path(__file__))))
    output(OUT/"candidate_inventory.csv",pd.DataFrame([dict(name=n,**s) for n,s in specs.items()]))


if __name__=="__main__":
    freeze()
