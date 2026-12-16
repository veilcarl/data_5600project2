"""Isolate the effect of cutoff adjudication and of administrative finals."""
import numpy as np
import pandas as pd

from common_retro import AUDIT, EVIDENCE, HIST, KEY, flag, output, read_projected, v3, verify_original, write_json
from common14 import joined
from players import IDS, MAP, add_duration, derive, load_previous
from reconstruct import D1_GAMES, frozen_residuals, future_boxes
from scores import GAME_FIELDS

GAME=("raw_under10","game_recent10_change")

def compare(a,b,fields,label):
    paired=a[KEY+list(fields)].merge(b[KEY+list(fields)],on=KEY,how="outer",
                                    validate="one_to_one",suffixes=("_a","_b"))
    assert len(paired)==340
    aggs=[]
    entries=[]
    for y,season in paired.groupby("season"):
        for field in fields:
            x=season[field+"_a"].to_numpy(float)
            z=season[field+"_b"].to_numpy(float)
            av,bv=np.isfinite(x),np.isfinite(z)
            delta=np.abs(z-x)
            changed=av&bv&~np.isclose(x,z,rtol=1e-8,atol=1e-8)
            missing=av!=bv
            good=av&bv
            aggs.append(dict(comparison=label,season=y,feature=field,entrants=len(x),
                             baseline_missing=int((~av).sum()),comparison_missing=int((~bv).sum()),
                             numeric_changes=int(changed.sum()),nulls_gained=int((av&~bv).sum()),
                             nulls_resolved=int((~av&bv).sum()),
                             mean_abs_all_pairs=float(delta[good].mean()) if good.any() else None,
                             median_abs_all_pairs=float(np.median(delta[good])) if good.any() else None,
                             max_abs=float(delta[good].max()) if good.any() else None))
            for i in np.flatnonzero(changed|missing):
                entries.append(dict(comparison=label,season=y,team_id=season.team_id.iloc[i],feature=field,
                                    absolute_difference=delta[i] if changed[i] else None,
                                    baseline_available=bool(av[i]),comparison_available=bool(bv[i])))
    return aggs,entries

def initial_scope():
    cuts=read_projected(D1_GAMES,GAME_FIELDS,IDS)
    cuts=cuts[cuts.season.eq(2021)]
    from common14 import EXP
    verified=read_projected(EXP/"cutoff/eligibility.csv",["game_id","strict_include"],IDS)
    keep=set(verified.loc[flag(verified.strict_include),"game_id"])
    return add_duration(cuts[cuts.game_id.isin(keep)])

def main():
    verify_original()
    table=v3()
    base=pd.read_csv(AUDIT/"unreleased_predictor_candidates.csv",dtype={"team_id":str},low_memory=False)
    target=base[KEY]
    g=pd.read_csv(AUDIT/"captures/games.csv.gz",dtype=IDS,low_memory=False)
    p=pd.read_csv(AUDIT/"captures/players.csv.gz",dtype=IDS,low_memory=False)
    review=pd.read_csv(EVIDENCE/"target_game_evidence.csv",dtype={"game_id":str})
    official_admin=set(review.loc[review.classification.eq("confirmed_administrative"),"game_id"])
    zero=g.pts.eq(0)|g.opp_pts.eq(0)
    prior=g.game_date.lt(g.selection_sunday_date)
    assert set(g.loc[zero,"game_id"])==official_admin
    admitted_ids=set(review.loc[flag(review.admit_in_conservative_date_sensitivity),"game_id"])
    date_ok=prior|g.game_id.isin(admitted_ids)
    strict_original=prior&~zero
    strict_updated=date_ok&~g.game_id.isin(official_admin)
    assert set(g.loc[strict_original,"game_id"])<=set(g.loc[strict_updated,"game_id"])
    form_all=joined(target,frozen_residuals(g,table))
    for c in GAME:
        np.testing.assert_allclose(base[c],form_all[c],rtol=1e-8,atol=1e-8,equal_nan=True)
    agg,entry=[],[]
    for name,mask in (("legacy_vs_strict_prior_local_date",strict_updated),
                      ("legacy_vs_exclude_all_stored_same_day",strict_original),
                      ("legacy_vs_exclude_admin_only",~g.game_id.isin(official_admin))):
        after=joined(target,frozen_residuals(g[mask],table))
        a,b=compare(form_all,after,GAME,name);agg+=a;entry+=b

    previous=initial_scope()
    def fetch(year):
        return load_previous(2021) if year==2021 else future_boxes(g,p,year)

    variants={}
    measures=[]
    for label,mask in (("original_pq_scope",strict_original),("verified_date_pq_scope",strict_updated),
                       ("hypothetical_admin_in_denominator",date_ok)):
        frame=pd.concat([previous,add_duration(g[mask])],ignore_index=True)
        qualities,national=derive(frame,fetch)
        variants[label]=joined(target,qualities)
        measures.append(national.assign(scenario=label))
    for c in MAP:
        np.testing.assert_allclose(base[c],variants["original_pq_scope"][c],rtol=1e-8,atol=1e-8,equal_nan=True)
    for baseline,other,name in (
        ("original_pq_scope","verified_date_pq_scope","pq_original_vs_restored_local_date"),
        ("hypothetical_admin_in_denominator","verified_date_pq_scope","pq_with_vs_without_administrative_finals")):
        a,b=compare(variants[baseline],variants[other],tuple(MAP),name)
        agg+=a;entry+=b
    output(EVIDENCE/"sensitivity_by_season.csv",pd.DataFrame(agg))
    output(EVIDENCE/"affected_entrant_deltas.csv",pd.DataFrame(entry))
    output(EVIDENCE/"national_pq_scope_sensitivity.csv",pd.concat(measures,ignore_index=True))
    columns=[*KEY,*MAP,"game_coverage","minute_coverage","general_dual_90","prior_national_dual_90",
             "prior_team_dual_90","continuity_status"]
    output(EVIDENCE/"pq_strict_date_audit_values.csv",variants["verified_date_pq_scope"][columns])
    game_scope=g.loc[flag(g.is_home),["season","game_id","team_id","opp_id"]].copy()
    scoped=game_scope.assign(earlier_phase_strict=strict_original[game_scope.index],
                             verified_local_date_strict=strict_updated[game_scope.index])
    totals=scoped.groupby("season",as_index=False).agg(legacy_games=("game_id","size"),
        strict_original_games=("earlier_phase_strict","sum"),strict_local_day_games=("verified_local_date_strict","sum"))
    output(EVIDENCE/"cutoff_denominators.csv",totals)
    write_json(EVIDENCE/"sensitivity_manifest.json",dict(
        original_residuals_replayed=True,original_pq_replayed=True,full_entrant_fields_preserved=True,
        confirmed_admin_games=len(official_admin),admitted_prior_local_date_games=len(admitted_ids),
        note="Residual scope effects condition on archived ratings to isolate the change in eligible games. The archived normalization remains contaminated. No repaired forecast or complete predictor table is emitted.",
        method_pq="The exact Phase 5 PQ200, minute and game validity masks and prior-retention rules are applied unchanged, seeded with just the pinned 2021 prior. Admin counterfactual retains the nonplayed rows only in denominators; it does not invent valid box scores."))

if __name__=="__main__":
    main()
