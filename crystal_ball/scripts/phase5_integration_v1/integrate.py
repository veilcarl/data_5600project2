"""Create the label-free entrant data, explicit feature dictionary and availability ledger."""
import numpy as np
import pandas as pd

from settings import CB, KAGGLE, KEY, OUT, RAW, RELEASE, V3, YEARS, audit_inputs, check_field, development, flag, h, merge, output, read, write_json


class Integration:
    def __init__(self, keys):
        self.keys=keys
        self.values={}
        self.entries=[]
        self.states=[]
        self.masks={}
        self.provenance=[]

    @property
    def frame(self):
        return pd.concat([self.keys,pd.DataFrame(self.values)],axis=1)

    def get(self,path,columns):
        return merge(self.keys,read(path,KEY+list(columns)))

    def add(self,name,values,family,formula,source,coverage,missing="source_missing",observed=None):
        assert name not in self.values and name not in KEY and len(values)==len(self.keys)
        value=pd.to_numeric(values,errors="raise")
        assert np.isfinite(value[value.notna()]).all(),name
        self.values[name]=value
        state=np.where(value.isna(),missing,np.where(value.eq(0),"observed_zero","complete"))
        if observed is not None:
            state=np.where(value.notna() & pd.notna(observed),observed,state)
        self.states.append(self.keys.assign(feature=name,family=family,status=state))
        self.entries.append(dict(feature=name,family=family,formula=formula,source=source,
            historical_availability="2005–2021, excludes 2020 as a target; see coverage by season",
            eligibility_and_limits=coverage,nonmissing=int(value.notna().sum()),numeric_zeros=int(value.eq(0).sum())))
        self.masks[name]=value.notna()

    def direct(self, block, family, names, source, coverage, missing="source_missing"):
        for output_name,(original,formula) in names.items():
            self.add(output_name,block[original],family,formula,source,coverage,missing)


def base(i):
    st=i.get(V3,["tournament_seed","adj_em","ft_pct","games_played","adj_drb_pct","adj_orb_pct",
                "adj_opp_tov_pct","wab_z","sos_rank"])
    i.add("log_seed",np.log(st.tournament_seed),"Core","Natural log of announced seed","v3", "Announced field, available")
    i.direct(st,"Core",{
        "tournament_seed":("tournament_seed","Announced integer NCAA tournament seed"),
        "adj_em":("adj_em","Stored selection-date adjusted offensive minus defensive efficiency"),
        "ft_pct":("ft_pct","Stored made free throws divided by attempts"),
        "games_played":("games_played","Stored legacy all-opponent games played"),
        "adj_drb_pct":("adj_drb_pct","Stored adjusted defensive rebounding percentage"),
        "adj_orb_pct":("adj_orb_pct","Stored adjusted offensive rebounding percentage"),
        "adj_opp_tov_pct":("adj_opp_tov_pct","Stored adjusted opponent turnover percentage"),
        "wab_z":("wab_z","Stored standardized wins above bubble"),
        "sos_rank":("sos_rank","Stored rank of schedule strength"),
    },"v3 MacFax legacy fields","Legacy reference scope and timings, fixed reproduction")
    diag=i.get(CB/"results/phase5_diagnostics/diagnostic_features.csv",
               ["raw_under10","inside_trapezoid","game_recent10_change"])
    i.direct(diag,"Core",{
        "raw_under10":("raw_under10","Share of valid sides with score margin per 100 possessions + opponent AdjEM - own AdjEM < -10"),
        "inside_trapezoid":("inside_trapezoid","Indicator inside fixed within-season national AdjEM versus tempo trapezoid"),
        "game_recent10_change":("game_recent10_change","Mean last-ten residual less all eligible residual mean, includes ties at boundary date"),
    },"Phase 5C diagnostic features","Legacy snapshots with at least 90% eligible possessions and ten valid games for residuals","legacy_box_coverage_failed")


def polls(i):
    path=RELEASE/"ap/independent_ap_predictors.csv"
    p=i.get(path,["preseason_rank","week6_rank","preseason_status","week6_status","preseason_votes",
                  "preseason_vote_status","ranked_change_preseason_minus_week6","preseason_poll_completeness","week6_poll_completeness"])
    assert p.preseason_poll_completeness.eq("complete").all() and p.week6_poll_completeness.eq("complete").all()
    for name, columns in (("preseason",("preseason_rank","preseason_status","pre_rank","pre_ranked")),
                          ("week6",("week6_rank","week6_status","ap_poll_week6","ap_ranked"))):
        rank_col,status_col,rank_new,ranked_new=columns
        r=p[rank_col]
        ranked=p[status_col].eq("ranked")
        assert ranked.equals(r.notna())
        i.add(rank_new,r.fillna(26),"K",f"Independent {name} rank, validated unranked encoded as 26",
            str(path.relative_to(CB)),"Verified complete poll, ties retained",observed=np.where(ranked,None,"genuine_unranked"))
        i.add(ranked_new,ranked.astype(int),"K",f"Independent {name} ranked indicator",
              str(path.relative_to(CB)),"Verified complete poll")
    i.add("pre_unranked_top2",(p.preseason_status.eq("unranked")&i.values["tournament_seed"].le(2)).astype(int),
         "K","Preseason unranked and seed one or two","Independent AP + announced seed","All development entrants, reproduction of Phase 5E")
    i.add("ap_rank_change",p.ranked_change_preseason_minus_week6,"K","Preseason rank minus Week 6 rank when ranked in both",
          "Independent AP","Missing if either poll genuinely unranked","structural_unranked_in_one_poll")
    i.add("preseason_vote_points",p.preseason_votes,"K","Published preseason AP total voting points",
          "Independent AP","Ranked teams only, historical vote gaps",
          np.where(p.preseason_status.eq("unranked"),"structural_unranked","votes_source_unavailable"))


def coaching(i):
    p=KAGGLE/"coach_features.csv"
    flags=["program_tenure_left_censored","first_year_at_current_program","career_first_year_observed",
        "career_first_year_confirmed","prior_ncaa_history_bounded_to_1985","interim_independent"]
    arcs=["appearances","wins","sweet_sixteen","elite_eight","final_fours","titles"]
    fields=[f"prior_ncaa_{c}_since_1985" for c in arcs]
    d=i.get(p,["assignment_status","program_tenure_seasons","prior_d1_head_coach_seasons_observed",
               "head_coaching_history_status"]+flags+fields)
    src=str(p.relative_to(CB))
    independent=read(RELEASE/"pilots/coach_selection_features.csv",KEY+["prior_d1_head_coach_seasons"])
    independent=merge(i.keys,independent)
    known_exact=independent.prior_d1_head_coach_seasons.combine_first(
        d.prior_d1_head_coach_seasons_observed.where(d.head_coaching_history_status.eq("verified_pre1985_career")))
    lower=d.prior_d1_head_coach_seasons_observed
    i.add("coach_years_lower",lower,"A","Completed observed D1 head-coaching seasons, with verified pre-1985 additions",
          src,"Lower bound when career origin is not independently known",
          observed=np.where(known_exact.notna(),"complete","observed_lower_bound"))
    i.add("coach_exact_years",known_exact,"A","Completed D1 years with reviewed independent career chronology",
          src+" and school evidence","Known career roots only","career_origin_unverified")
    i.add("coach_years10",pd.Series(np.where(lower.ge(10),1, np.where(known_exact.notna(),known_exact.ge(10),np.nan))),
          "A","At least ten completed D1 years; lower bound >=10 proves yes and exact history below 10 proves no",
          src,"Unknown when lower bound below threshold and exact career start absent","career_threshold_unverified")
    cens=flag(d.program_tenure_left_censored).eq(True)
    i.add("coach_program_year",d.program_tenure_seasons.where(~cens),"A","Season number of current continuous program tenure",
         src,"Exclude program stints reaching the 1985 boundary without corroboration","left_censored")
    i.add("coach_first_program",flag(d.first_year_at_current_program).astype(float).where(~cens),"A",
         "First observed head-coaching season at current program, inclusive of verified career history",src,
         "A different program can be first without first year in D1 coaching","left_censored")
    i.add("coach_first_observed",flag(d.career_first_year_observed).astype(float),"A",
          "No prior D1 assignment in observed dataset and no verified earlier career",src,"Observed history only",
          observed=np.where(flag(d.career_first_year_observed).eq(True),"first_observed_not_confirmed",None))
    actual=flag(d.career_first_year_confirmed).astype(float)
    # The source's absent true values reflect limited independent first-ever evidence.
    i.add("coach_first_actual",actual,"A","First actual D1 head-coaching year if confirmed",src,"Unverified new careers left blank","career_origin_unverified")
    i.add("coach_interim",flag(d.interim_independent).astype(float),"A","Independently verified interim coaching status",src,
          "Only case-by-case archival verification", "interim_status_unverified")
    i.add("coach_left_censored",flag(d.prior_ncaa_history_bounded_to_1985).astype(float),"A","Known career touches earliest NCAA history boundary",
          src,"Coverage control and descriptive flag")
    pc=flag(d.prior_ncaa_history_bounded_to_1985).eq(True)
    for name,col in zip(arcs,fields,strict=True):
        i.add("coach_prev_"+name,d[col].where(~pc),"B",f"Completed prior {name.replace('_',' ')} in NCAA games, since 1985",
              src,"Prior tournament only. Known left-censored careers masked, zeros refer to the observed window",
              np.where(pc,"left_censored","prior_record_unavailable"))
        i.add("coach_prev_"+name+"_lower",d[col],"B",f"Observed lower bound for previous NCAA {name.replace('_',' ')} since 1985",
              src,"Lower bounds kept for descriptive checks. Known truncated zero is not a model input",
              observed=np.where(pc,"left_censored_lower_bound",None))


def conference(i):
    path=KAGGLE/"conference_team_features.csv"
    fields=["tournament_status","participation","first_played_game_result","played_results_complete_in_strict","listed_played_games",
       "strict_played_games","strict_wins","strict_losses","played_wins_for_advancement","known_administrative_advances",
       "verified_opening_byes","championship_strict_verified","automatic_bid_independently_verified","scoring_margin_per_game",
       "adjusted_margin_per100","days_from_team_last_game_to_selection"]
    d=i.get(path,fields)
    src=str(path.relative_to(CB))
    participation=flag(d.participation)
    valid=flag(d.played_results_complete_in_strict).eq(True)
    no_tour=d.tournament_status.isin(["known_no_tournament","season_canceled"])
    blank=np.select([no_tour,participation.eq(False),d.tournament_status.isna()],
       ["structural_no_tournament","structural_nonparticipant","tournament_identity_unavailable"],"opener_or_cutoff_unverified")
    opener=d.first_played_game_result.map({"loss":1,"win":0})
    i.add("conf_first_lost",opener,"C","Loss in earliest verified played game of reconciled source tournament",
      src,"Source knockout graph verified, first date not tied, MacFax cutoff eligible, byes and advances remain separate",blank)
    i.add("conf_participated",participation.astype(float),"C","Listed tournament participation or verified administrative matchup",src,
       "False is source-confirmed nonparticipant. Independent or unobserved entries may be unknown",blank,
       observed=np.where(no_tour,"structural_no_tournament",None))
    i.add("conf_title",flag(d.championship_strict_verified).astype(float),"C","Conference champion from official graph with complete strict team schedule",
       src,"Complete strict played record required. Title does not imply automatic bid",blank)
    i.direct(d.assign(strict_wins=d.strict_wins.where(valid),strict_losses=d.strict_losses.where(valid)),"C",{
       "conf_wins":("strict_wins","Wins in complete strict played conference tournament"),
       "conf_losses":("strict_losses","Losses in complete strict played conference tournament"),
       "conf_advancement":("played_wins_for_advancement","Advancement from verified played wins"),
       "conf_margin":("scoring_margin_per_game","Average scoring margin across complete strict tournament"),
       "conf_margin_adjusted":("adjusted_margin_per100","Average per-100 margin plus strict research opponent AdjEM"),
       "conf_rest":("days_from_team_last_game_to_selection","Venue-local calendar days from final played game to Selection Sunday"),
       "conf_admin":("known_administrative_advances","Verified no-play administrative advances among listed events"),
       "conf_byes":("verified_opening_byes","Official independently reviewed opening byes"),
    },src,"Known nonplayed advances are separate and there is no inferred bid. Within strict game eligibility",blank)
    i.add("conf_aq",flag(d.automatic_bid_independently_verified).astype(float),"C","Independently verified automatic bid result",src,
          "Only adjudicated source events","automatic_bid_unverified")
    i.provenance.append(i.keys.assign(conference_history=d.tournament_status, conference_opener=d.first_played_game_result))
    i.add("conf_no_tournament",no_tour.astype(float).where(d.tournament_status.notna()),"C",
       "Source confirms no tournament or canceled conference season",src,"Audit and sensitivity flag")


def player(i):
    p=RELEASE/"player/team_player_quality_features.csv"
    fields={
       "D":{"pq_rotation":("rotation_weighted_pq200","Minutes-weighted PQ200 across qualified rotation"),
            "pq_top8":("top_eight_weighted_pq200","Minutes-weighted PQ200 among top eight by minutes"),
            "pq_ts":("rotation_weighted_true_shooting","Minutes-weighted qualified player PTS/[2(FGA+0.475FTA)]")},
       "E":{"pq_star":("best_pq200","Highest PQ200 among rotation qualified players"),
            "pq_second":("second_best_pq200","Second highest qualified PQ200"),
            "pq_top3":("top_three_mean_pq200","Average top-three qualified PQ200"),
            "pq_cast":("cast_weighted_pq200","Minutes-weighted PQ200 of qualified players other than highest"),
            "pq_gap":("star_minus_cast_pq200","Best PQ200 minus supporting cast quality"),
            "pq_dispersion":("pq200_minute_weighted_sd","Minutes-weighted standard deviation of qualified PQ200"),
            "pq_depth":("effective_productive_rotation","Inverse concentration of positive above-baseline production")},
       "F":{"pq_return":("returning_value_share","Positive above-baseline current value share from verified same-program returners"),
            "pq_transfer":("transfer_value_share","Positive above-baseline current value share from verified D1 transfers"),
            "pq_retained":("previous_above_baseline_value_retained_share","Prior program positive production share represented by verified current returners")},
       "G":{"pq_bench":("true_nonstarter_pq1_per40","Fixed production per 40 among verified nonstarters only")},
    }
    status=i.get(p,["general_dual_90","starter_dual_90","prior_national_dual_90","prior_team_dual_90","continuity_status"]+
         [v[0] for family in fields.values() for v in family.values()])
    general=flag(status.general_dual_90).eq(True)
    starter=flag(status.starter_dual_90).eq(True)
    reasons={"D":np.where(general,"rotation_metric_unavailable","general_90_gate_failed"),
             "E":np.where(general,"structural_or_rotation_metric_unavailable","general_90_gate_failed"),
             "F":np.select([status.continuity_status.eq("unknown_origin_above_10pct"),
                   status.continuity_status.eq("zero_above_baseline_value"),~general,~flag(status.prior_national_dual_90).eq(True)],
                   ["historical_origin_unverified","structural_zero_value_denominator","general_90_gate_failed","prior_coverage_gate_failed"],
                   "prior_program_coverage_or_identity_unverified"),
             "G":np.where(starter,"structural_no_qualified_nonstarters","starter_90_gate_failed")}
    for family,key in fields.items():
        i.direct(status,family,key,str(p.relative_to(CB)),
                 "Per-season strict eligible D1 boxes. PQ1 with 200-minute national shrinkage. 20% rotation threshold. Family-specific dual 90% game/minute gate.",
                 reasons[family])
    i.provenance.append(i.keys.assign(player_continuity=status.continuity_status))
    v=i.get(RELEASE/"player/team_player_quality_coverage.csv",["general_game_cov","general_minute_cov","starter_game_cov","starter_minute_cov"])
    i.direct(v,"Control",{k:(k,"Coverage fraction "+k.replace("_"," ")) for k in v if k not in KEY},
             "Player-release coverage ledger","Missingness control")
    aux=RAW/"player_sensitivity.csv"
    fields={f"pq_{col}_{suffix}":(f"pq_{col}_{suffix}",f"PQ {col} under sensitivity {suffix}") for col in
       ("rotation","star","cast") for suffix in ("100","400","g80","g95")}
    fields.update({f"bench_g{v}":(f"bench_g{v}",f"Nonstarter fixed production at dual {v}% gate") for v in (80,95)})
    i.direct(i.get(aux,fields),"Sensitivity",fields,str(aux.relative_to(CB)),
             "Gate and shrinkage sensitivity, exact source reconstruction","sensitivity_gate_failed")


def rankings(i):
    src=KAGGLE/"massey/consensus_features.csv"
    meanings={"consensus_median":"Median national ordinal","consensus_mean":"Mean national ordinal",
      "consensus_best":"Best ordinal rank","consensus_worst":"Worst ordinal rank","top_5_share":"Share of systems ranking top five",
      "top_10_share":"Share of systems ranking top ten","top_25_share":"Share of systems ranking top 25",
      "consensus_field_rank_minus_seed_midpoint":"Consensus field rank less announced seed-line midpoint",
      "consensus_median_minus_strict_research_adjem_rank":"Median national ordinal less strict research AdjEM rank"}
    changes={"consensus_iqr":"Interquartile range of national ordinals","consensus_sd":"Population SD across national ordinals",
       "early_rank_improvement_median":"Median within-system early rank minus pre-selection rank",
       "recent_rank_improvement_per_week_median":"Median within-system final observed improvement per week over recent snapshots",
       "season_rank_sd_median":"Median within-system rank SD across eligible season snapshots"}
    raw=read(src,KEY+["panel","latest_snapshot_day","expected_systems","observed_systems","team_system_coverage"]+
                 list(meanings)+list(changes))
    assert raw.latest_snapshot_day.dropna().le(128).all()
    for panel,prefix,family in (("balanced","bal","H"),("available","av","I")):
        d=merge(i.keys,raw[raw.panel.eq(panel)].drop(columns="panel"))
        assert not (panel=="balanced" and set(d.expected_systems.dropna())!={6})
        for k,desc in (meanings|changes).items():
            key=f"massey_{prefix}_{k.removeprefix('consensus_').removesuffix('_median')}"
            i.add(key,d[k],"J" if k in changes else family,desc,str(src.relative_to(CB)),
                  "Four-day release guard. At least three systems per derived value. Research-only, retrospective system roster.", 
                  "insufficient_rank_systems_or_dates")
        i.add(f"massey_{prefix}_coverage",d.team_system_coverage,"Control","Observed qualifying systems / expected for panel",
              str(src.relative_to(CB)),"Research-only coverage control")
        i.provenance.append(i.keys.assign(**{f"{prefix}_latest_day":d.latest_snapshot_day,
                    f"{prefix}_expected_systems":d.expected_systems,f"{prefix}_observed_systems":d.observed_systems}))
    aux=RAW/"massey_sensitivity.csv"
    fields={"massey_bal7_median":("massey_bal7_median","Fixed six-system median with seven-day guard"),
            "massey_bal7_iqr":("massey_bal7_iqr","Fixed six-system rank IQR with seven-day guard"),
            "massey_av7_median":("massey_av7_median","Available-system median with seven-day guard"),
            "massey_prior_panel_median":("massey_prior_panel_median","Median across systems eligible in every preceding development season")}
    i.direct(i.get(aux,fields),"Sensitivity",fields,str(aux.relative_to(CB)),
             "No future ranking data used for the prior-only roster. Earlier date sensitivity","insufficient_rank_systems_or_dates")


def scoring(i):
    src=RELEASE/"scoring/team_kill_shot_features.csv"
    fs={"margin_per_100_possessions":"Kill Shot margin per 100 observed possessions",
        "pct_games_generated":"Percentage of validated games with a generated Kill Shot",
        "recent_generated_per_game":"Generated Kill Shots per game in validated last five"}
    d=i.get(src,["game_coverage","valid_possession_coverage","possession_input_game_coverage",*fs])
    i.direct(d,"Control",{f"kill_{f}":(f,f.replace("_"," ")) for f in ["game_coverage","valid_possession_coverage",
               "possession_input_game_coverage"]},str(src.relative_to(CB)),"Scoring acquisition coverage")
    for level in (80,90,95):
        ok=d[["game_coverage","valid_possession_coverage","possession_input_game_coverage"]].ge(level/100).all(axis=1)
        for k,desc in fs.items():
            i.add(f"kill_{k}_g{level}",d[k].where(ok),"L",desc,str(src.relative_to(CB)),
                 f"Restricted only. Team game, possession and possession-input coverage >= {level}%, never opponent-adjusted",
                 np.where(ok,"sequence_window_unavailable",f"kill_shot_{level}_gate_failed"))
    i.provenance.append(i.keys.assign(kill_valid_games_share=d.game_coverage))


def snapshots(i):
    src=RAW/"snapshot_features.csv"
    selected={"adj_em":"Reconstructed adjusted efficiency margin","ft_d1":"D1 free-throw makes / attempts",
              "under10":"Snapshot-specific minus-ten residual share","trap":"Snapshot-specific national trapezoid membership",
              "form_recent10":"Snapshot-specific last-ten vs season residual mean",
              "balance_floor":"Weaker of standardized adjusted offense and defensive strength",
              "d1_games":"Count of eligible D1 games"}
    data=read(src,KEY+["snapshot",*selected])
    for tag in ("A","B","C"):
        d=merge(i.keys,data[data.snapshot.eq(tag)].drop(columns="snapshot"))
        for name,desc in selected.items():
            i.add(f"snap{tag}_{name}",d[name],"Snapshot",desc,str(src.relative_to(CB)),
                  f"Snapshot {tag}, common population and verified D1 raw-box calculation, full game scope held fixed within lane",
                  "snapshot_box_coverage_unavailable")


def main():
    integrity=audit_inputs()
    d=development(read(V3,KEY+["made_tournament","is_reclassifying"]))
    keys=d.loc[flag(d.made_tournament).eq(True)&flag(d.is_reclassifying).eq(False),KEY].sort_values(KEY).reset_index(drop=True)
    check_field(keys)
    i=Integration(keys)
    for f in (base,polls,coaching,conference,player,rankings,scoring,snapshots):
        f(i)
    state=pd.concat(i.states,ignore_index=True)
    dictionary=pd.DataFrame(i.entries)
    assert set(i.frame)-set(KEY)==set(dictionary.feature) and not set(i.frame)&{"y","champion","made_f4"}
    for family in dictionary.family.unique():
        if family not in ("Core","Control","Sensitivity","Snapshot"):
            selector=dictionary[dictionary.family.eq(family)].feature.tolist()
            # Missingness-only benchmark uses the primary model-facing definition subset.
            core=[f for f in selector if not f.endswith("_lower") and f not in ("coach_exact_years","coach_first_actual",
                         "coach_interim","conf_aq","conf_byes","preseason_vote_points")
                  and (family!="L" or f.endswith("_g90"))]
            if core:
                i.add(f"missing_{family}",1-i.frame[core].notna().mean(axis=1),"Control",
                      "Share of declared primary family fields absent for the entrant","Field-level coverage audit",
                      "Missingness-only control. Unknown remains measurable")
    dictionary=pd.DataFrame(i.entries)
    status=pd.concat(i.states,ignore_index=True)
    family_coverage=[]
    for family in dictionary.family.unique():
        cols=dictionary.loc[dictionary.family.eq(family),"feature"]
        for y,g in i.frame.groupby("season"):
            usable=g[cols].notna()
            family_coverage.append(dict(season=y,family=family,entrants=len(g),predictors=len(cols),
                entrants_with_any=int(usable.any(axis=1).sum()),entrants_with_all=int(usable.all(axis=1).sum()),
                observed_feature_cells=int(usable.sum().sum())))
    output(RAW/"development_predictors.csv",i.frame)
    output(RAW/"entrant_availability.csv",status)
    prov=keys
    for part in i.provenance:
        prov=merge(prov,part)
    output(RAW/"entrant_provenance_flags.csv",prov)
    output(OUT/"feature_dictionary.csv",dictionary)
    output(OUT/"coverage_by_feature_and_reason.csv",status.groupby(["season","family","feature","status"]).size().rename("entrants").reset_index())
    output(OUT/"entrant_family_coverage.csv",pd.DataFrame(family_coverage))
    write_json(OUT/"integration_inputs.json",dict(**integrity,rows=len(i.frame),labels_present=False,
        predictors=len(dictionary),predictors_sha256=h(RAW/"development_predictors.csv"),
        inputs={str(p.relative_to(CB)):h(p) for p in [RAW/"snapshot_features.csv",RAW/"player_sensitivity.csv",
             RAW/"massey_sensitivity.csv",CB/"results/phase5_diagnostics/diagnostic_features.csv",RELEASE/"derived_table_schemas.csv"]}))


if __name__=="__main__":
    main()
