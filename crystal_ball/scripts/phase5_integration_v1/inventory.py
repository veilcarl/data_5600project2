"""Freeze the outcome-free Phase 5F candidate inventory before new fits."""
import json

import pandas as pd

from settings import APFREE, CB, GRID, LEAD, OUT, RAW, YEARS, check_field, h, output, read, write_json

P03=("log_seed","ap_poll_week6","ft_pct")
P05=("adj_em","log_seed","ft_pct")
P06=("adj_em","log_seed","ap_poll_week6","ft_pct")
RAW_TRAP=("raw_under10","inside_trapezoid")
LEADING=P03+RAW_TRAP+("pre_unranked_top2",)
CHALLENGER=P05+RAW_TRAP
GROUP={
 "A":("coach_years_lower","coach_program_year","coach_first_program"),
 "B":("coach_prev_appearances","coach_prev_final_fours"),
 "C":("conf_first_lost","conf_margin_adjusted","conf_rest"),
 "D":("pq_rotation","pq_ts"),
 "E":("pq_star","pq_cast","pq_depth"),
 "F":("pq_return","pq_retained"),
 "G":("pq_bench",),
 "H":("massey_bal_median","massey_bal_top_10_share"),
 "I":("massey_av_median","massey_av_top_10_share"),
 "J":("massey_bal_iqr","massey_bal_recent_rank_improvement_per_week","massey_bal_season_rank_sd"),
 "K":("pre_rank","pre_ranked"),
}
INDIVIDUAL={
 "A":("coach_years_lower","coach_years10","coach_program_year","coach_first_program","coach_first_observed"),
 "B":("coach_prev_appearances","coach_prev_wins","coach_prev_sweet_sixteen","coach_prev_elite_eight","coach_prev_final_fours","coach_prev_titles"),
 "C":("conf_first_lost","conf_title","conf_advancement","conf_margin","conf_margin_adjusted","conf_rest","conf_admin"),
 "D":("pq_rotation","pq_top8","pq_ts"),
 "E":("pq_star","pq_second","pq_top3","pq_cast","pq_gap","pq_dispersion","pq_depth"),
 "F":("pq_return","pq_transfer","pq_retained"),
 "G":("pq_bench",),
 "H":("massey_bal_median","massey_bal_mean","massey_bal_top_5_share","massey_bal_top_10_share",
      "massey_bal_top_25_share","massey_bal_field_rank_minus_seed_midpoint"),
 "I":("massey_av_median","massey_av_mean","massey_av_top_10_share"),
 "J":("massey_bal_iqr","massey_bal_sd","massey_bal_early_rank_improvement",
      "massey_bal_recent_rank_improvement_per_week","massey_bal_season_rank_sd"),
 "K":("pre_rank","pre_ranked","ap_rank_change","preseason_vote_points","pre_unranked_top2"),
}
COMBO={
 "career_and_conference":("coach_years_lower","coach_prev_wins","conf_first_lost","conf_rest"),
 "rotation_and_cast":("pq_rotation","pq_gap","pq_depth"),
 "star_and_continuity":("pq_star","pq_cast","pq_retained"),
 "balanced_level_and_movement":("massey_bal_median","massey_bal_iqr","massey_bal_recent_rank_improvement_per_week"),
 "compact_mixed":("coach_program_year","conf_first_lost","pq_rotation","massey_bal_median"),
 "compact_local":("pq_rotation","pq_gap","pq_retained"),
}
STRESS_FAMILIES={
 "A":("coach_years_lower",),"B":("coach_prev_wins",),"C":("conf_first_lost",),
 "D":("pq_rotation",),"E":("pq_gap",),"F":("pq_return",),"G":("pq_bench",),
 "H":("massey_bal_median",),"J":("massey_bal_iqr",),"K":("pre_rank",),"I":("massey_av_top_10_share",)
}
POOL_NAMES=("academic","ap_free","macfax_only","balanced_consensus","strict_snapshot")


def synthesize(table, dictionary):
    specs={}
    subsets={"full":list(YEARS)}
    declined=[]
    available=set(table)

    def add(name, cols, category, reference, window="full", prep="median"):
        cols=tuple(dict.fromkeys(cols))
        if name in specs:
            raise ValueError(name)
        assert set(cols)<=available and (not cols or reference)
        specs[name]=dict(columns=list(cols),category=category,reference=reference,window=window,preprocess=prep)

    def strength(c):
        finite=table[c].dropna()
        # An eligibility gate based only on availability and support, before labels.
        return len(finite)>=25 and finite.nunique()>=2 and table.loc[table[c].notna(),"season"].nunique()>=4

    bases={"P03":P03,"P05":P05,"P06":P06,"P03_raw_trap":P03+RAW_TRAP,LEAD:LEADING,APFREE:CHALLENGER,
           "P13_raw_recent":P03+("adj_drb_pct","adj_orb_pct","raw_under10","game_recent10_change"),
           "P15_raw_recent":P03+("games_played","raw_under10","game_recent10_change"),
           "P16_raw_recent":P06+("adj_opp_tov_pct","adj_orb_pct","adj_drb_pct","raw_under10","game_recent10_change"),
           "B12_fixed":("adj_em","wab_z","sos_rank"),
           "seed_efficiency":("log_seed","adj_em")}
    for name,cols in bases.items():
        add(name,cols,"reference",name)

    for base in ("P03","P05",LEAD):
        for family, fields in INDIVIDUAL.items():
            for f in fields:
                if f in bases[base]:
                    continue
                if strength(f):
                    add(f"{base}__{f}",bases[base]+(f,),"individual",base)
                else:
                    declined.append(dict(feature=f,baseline=base,reason="insufficient observed support"))
        for family, cols in GROUP.items():
            add(f"{base}__group_{family}",bases[base]+cols,"family",base)
    for f in ("coach_exact_years","coach_first_actual","coach_interim","conf_aq","conf_byes"):
        declined.append(dict(feature=f,baseline="all",reason="descriptive only: incomplete independent verification or sparse support"))
    for base in ("P05",LEAD,APFREE):
        for combo, cols in COMBO.items():
            add(f"{base}__{combo}",bases[base]+cols,"combined",base)
    broad = tuple(p for cols in STRESS_FAMILIES.values() for p in cols)
    add("full_family_stress",LEADING+broad,"ablation_reference",LEAD)
    for family,items in STRESS_FAMILIES.items():
        remain=tuple(c for c in broad if c not in items)
        cols=LEADING+remain
        add(f"stress_without_{family}",cols,"ablation","full_family_stress")
    add("stress_without_all_AP",
        tuple(c for c in LEADING+broad if dictionary.get(c)!="K"),"ablation","full_family_stress")

    local_missing=("missing_D","missing_E","missing_F","missing_G")
    global_missing=tuple(f"missing_{c}" for c in "ABCDEFGHIJK")
    add("uniform",(),"control","uniform")
    add("missingness_only",global_missing,"control","uniform")
    add("local_missingness_only",local_missing,"control","uniform")
    add("P05_plus_missingness",P05+global_missing,"control","P05")
    add("P05_plus_local_missingness",P05+local_missing,"control","P05")
    add("lead_plus_missingness",LEADING+global_missing,"control",LEAD)

    for alt in ("100","400","g80","g95"):
        vals=(f"pq_rotation_{alt}",f"pq_star_{alt}",f"pq_cast_{alt}")
        add(f"lead_pq_sensitivity_{alt}",LEADING+vals,"sensitivity","lead_pq_sensitivity_primary")
    add("lead_pq_sensitivity_primary",LEADING+("pq_rotation","pq_star","pq_cast"),"sensitivity",LEAD)
    for threshold in (80,95):
        add(f"lead_bench_sensitivity_{threshold}",LEADING+(f"bench_g{threshold}",),"sensitivity",f"{LEAD}__group_G")
    for base in ("P05",LEAD):
        add(f"{base}_balanced4_median",bases[base]+("massey_bal_median",),"sensitivity",base)
        add(f"{base}_balanced7_median",bases[base]+("massey_bal7_median",),"sensitivity",f"{base}_balanced4_median")
        add(f"{base}_available4_median",bases[base]+("massey_av_median",),"sensitivity",base)
        add(f"{base}_available7_median",bases[base]+("massey_av7_median",),"sensitivity",f"{base}_available4_median")
        add(f"{base}_historical_roster_median",bases[base]+("massey_prior_panel_median",),"sensitivity",f"{base}_balanced4_median")
        add(f"{base}_mean_impute",bases[base]+GROUP["E"]+GROUP["F"],"imputation_sensitivity",f"{base}_median_impute",prep="mean")
        add(f"{base}_median_impute",bases[base]+GROUP["E"]+GROUP["F"],"imputation_sensitivity",base)
    starter_share=table.groupby("season").pq_bench.agg(lambda g:g.notna().mean())
    starter=list(starter_share[starter_share>=.60].index.astype(int))
    if len(starter)>=6:
        subsets["starter_supported"]=starter
        add("starter_matched_base",LEADING,"restricted_reference","starter_matched_base","starter_supported")
        add("starter_primary_90",LEADING+("pq_bench",),"starter_window","starter_matched_base","starter_supported")
        for g in (80,95):
            add(f"starter_sensitivity_{g}",LEADING+(f"bench_g{g}",),"starter_window","starter_primary_90","starter_supported")
    kills={g:f"kill_margin_per_100_possessions_g{g}" for g in (80,90,95)}
    coverage=table.groupby("season")[kills[90]].agg(lambda v:v.notna().mean())
    window=list(coverage[coverage>=.20].index.astype(int))
    if len(window)>=6:
        subsets["kill_restricted"]=window
        for base in ("P05",LEAD):
            code="kill_base_"+base
            controls=("kill_game_coverage","kill_valid_possession_coverage","missing_L")
            add(code,bases[base],"restricted_reference",code,"kill_restricted")
            add(f"kill_coverage_{base}",bases[base]+controls,"kill_control",code,"kill_restricted")
            add(f"kill_onlycoverage_{base}",controls,"kill_control",code,"kill_restricted")
            for g,f in kills.items():
                add(f"kill_{base}_g{g}",bases[base]+(f,),"kill_exploratory",code,"kill_restricted")
                add(f"kill_{base}_controlled_g{g}",bases[base]+controls+(f,),"kill_exploratory",f"kill_coverage_{base}","kill_restricted")
            add(f"kill_{base}_incidence",bases[base]+("kill_pct_games_generated_g90",),"kill_exploratory",code,"kill_restricted")
    else:
        declined.append(dict(feature="Kill Shot restricted pool",baseline="all",reason="fewer than six seasons at 20% entrant coverage"))

    for lane in "ABC":
        s=lambda *cols:tuple(f"snap{lane}_{c}" for c in cols)
        core=("log_seed",)+s("adj_em","ft_d1")
        add(f"snap_{lane}_core",core,"snapshot",f"snap_{'A' if lane=='B' else 'B' if lane=='C' else 'A'}_core")
        add(f"snap_{lane}_trap",core+s("under10","trap"),"snapshot",f"snap_{'A' if lane=='B' else 'B' if lane=='C' else 'A'}_trap")
        add(f"snap_{lane}_recent",core+s("under10","form_recent10"),"snapshot",f"snap_{'A' if lane=='B' else 'B' if lane=='C' else 'A'}_recent")
        add(f"snap_{lane}_geometry",("log_seed",)+s("adj_em","balance_floor","trap"),"snapshot",
            f"snap_{'A' if lane=='B' else 'B' if lane=='C' else 'A'}_geometry")
    add("snap_C_local_player",tuple(specs["snap_C_core"]["columns"])+GROUP["D"],"snapshot","snap_C_core")
    add("snap_C_local_star",tuple(specs["snap_C_core"]["columns"])+("pq_star","pq_cast"),"snapshot","snap_C_core")
    add("snap_C_local_return",tuple(specs["snap_C_core"]["columns"])+("pq_retained",),"snapshot","snap_C_core")

    restrictions=set("ABCHIJK")
    local=[]
    for name,spec in specs.items():
        fields=spec["columns"]
        if (spec["window"]=="full" and fields and not any(dictionary[f] in restrictions for f in fields)
            and not any(f.startswith(("massey_","missing_","snapA_","snapB_","snapC_")) for f in fields)
            and spec["category"] in ("reference","family","combined")):
            local.append(name)
    base_candidates=("P03","P05","P06","B12_fixed","seed_efficiency","P03_raw_trap",LEAD,APFREE)
    academic=list(base_candidates)+[f"{base}__group_{g}" for base in ("P05",LEAD) for g in GROUP]+[
       f"{base}__{group}" for base in (LEAD,APFREE) for group in COMBO]
    apfree=[n for n in academic if not any(dictionary[c]=="K" for c in specs[n]["columns"])]
    balance_candidates=[n for n in academic if not any(dictionary[c]=="I" or c.startswith("massey_av_") for c in specs[n]["columns"])]
    pools={
      "academic":academic,"ap_free":apfree,"macfax_only":local,"balanced_consensus":balance_candidates,
      "strict_snapshot":[n for n in specs if n.startswith("snap_C_")],
    }
    for pool,names in pools.items():
        assert len(names)==len(set(names)) and names
        if pool=="macfax_only":
            assert not any(dictionary[c] in restrictions for n in names for c in specs[n]["columns"])
        assert not any(dictionary[c]=="L" for n in names for c in specs[n]["columns"])
    assert all(s["reference"] in specs for s in specs.values())
    return specs,pools,subsets,declined,dict(kill_fraction_by_season=coverage.to_dict(),starter_fraction_by_season=starter_share.to_dict())


def main():
    t=read(RAW/"development_predictors.csv")
    check_field(t)
    assert not set(t)&{"y","f4","made_f4","champion"}
    d=read(OUT/"feature_dictionary.csv").set_index("feature").family.to_dict()
    specs,pools,subsets,skipped,diagnostics=synthesize(t,d)
    df=pd.DataFrame([(dict(model=n,**spec)|{"columns":"|".join(spec["columns"])}) for n,spec in specs.items()])
    output(OUT/"fixed_candidate_inventory.csv",df)
    output(OUT/"screen_exclusions.csv",pd.DataFrame(skipped))
    write_json(OUT/"frozen_inventory.json",dict(
        specs=specs,nested_pools=pools,windows=subsets,quality_window_diagnostics=diagnostics,
        ridge_grid=GRID,fixed_penalty=.3,conservative_tolerance=.05,
        forward_minimum_years={"full":8,"restricted":4},
        primary_pool_has_no_kill_shots=True,labels_loaded=False,
        predictors_sha256=h(RAW/"development_predictors.csv"),dictionary_sha256=h(OUT/"feature_dictionary.csv"),
        inventory_source_sha256=h(CB/"scripts/phase5_integration_v1/inventory.py")))


if __name__ == "__main__":
    main()
