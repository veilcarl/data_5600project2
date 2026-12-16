"""Validate safe parts of the retrospective package and enforce the contamination hold."""
from pathlib import Path
import re
import subprocess
import sys

import pandas as pd

from common_retro import AUDIT, CB, EVIDENCE, HERE, HIST, KEY, MACFAX, ORIGINAL_FILES, OLD_VALIDATION, OUT, RETRO, ROOT, flag, js, publish, sha, verify_original, write_json
from common14 import load, read_projected
from lineage import VINTAGE, git

VOLATILE_FIELDS={
    "adj_em":"The pre-tournament solver loads full-season national efficiency and pace.",
    "adj_drb_pct":"The pre-tournament four-factor pass uses full-season national offensive rebounding rate.",
    "adj_orb_pct":"The pre-tournament four-factor pass uses full-season national offensive rebounding rate.",
    "adj_opp_tov_pct":"The pre-tournament four-factor pass uses full-season national turnover rate.",
    "inside_trapezoid":"Inherits archived AdjEM and adjusted tempo.",
    "raw_under10":"Uses archived team and opponent AdjEM in each game residual.",
    "game_recent10_change":"Uses archived AdjEM both in recent and full-window game residuals.",
    "sos_rank":"Archived SOS ranks depend on opponents' archived AdjEM.",
    "wab_z":"Archived WAB uses national efficiency, HCA and sigma, plus archived ratings. The standardized release inherits those inputs.",
}
LIMITS=[
    "Confirmed post-cutoff information entered the November 13 v3 build through full-season national normalization. This is separate from 2026 neutral-site methodology drift.",
    "Official intake and retrospective predictor release are blocked by the no-confirmed-post-cutoff rule. The original candidates remain unchanged at the prior private path and must not be scored.",
    "Date sensitivities restore corroborated earlier civil dates. They do not establish official publication by an exact cutoff for the remaining games.",
    "Administrative exclusions were tested without relaxing the original 90% player box coverage or changing continuity rules.",
    "No tournament evaluation outcomes or parameters were read for this audit. Archives were streamed locally with date and field projections.",
]

def locked_validator():
    validator=HERE.parent/"phase14_historical_v1/phase14b_validate_intake.py"
    assert sha(validator)==js(OLD_VALIDATION)["validation_script_sha256"]
    return validator

def check_topology(contract):
    validator=load(locked_validator(),"retrospective_original_validator_graph")
    origins={dest:AUDIT/f for dest,f in ORIGINAL_FILES.items()}
    t=pd.read_csv(origins["bracket_teams.csv"],dtype={"team_id":str})
    s=pd.read_csv(origins["bracket_slots.csv"],dtype={"slot":str,"a":str,"b":str})
    assert list(t)==contract["topology_teams"] and list(s)==contract["topology_slots"]
    assert t.team_id.str.fullmatch(r"[1-9][0-9]*").all() and not t.duplicated(KEY).any()
    p=read_projected(origins["predictors.csv"],KEY+["tournament_seed"],{"team_id":str})
    match=t.merge(p,on=KEY,how="outer",validate="one_to_one")
    assert match.seed.eq(match.tournament_seed).all()
    for y in HIST:
        d=t[t.season.eq(y)]
        assert len(d)==68
        validator.graph(d,s[s.season.eq(y)])
    return origins,len(t),len(s)

def source_components():
    for cmd,strings in (("compute_wab",["nat_avg_ortg = nat_avg.avg_ortg","team_ratings=team_rating"]),
                        ("compute_sos",["opp_adjem = opp_ratings.adj_em","is_pre_tournament=is_pre_tournament"])):
        body=git("show",f"{VINTAGE}:backend/ncaa/management/commands/{cmd}.py")
        assert all(key in body for key in strings)

    pp=CB/"results/phase5_integration_v1/feature_dictionary.csv"
    dictionary=pd.read_csv(pp).set_index("feature")
    def documentation(fields):
        return {f:dict(definition=dictionary.loc[f,"formula"],source=dictionary.loc[f,"source"],
                       original_constraints=dictionary.loc[f,"eligibility_and_limits"],
                       known_postcutoff_dependency=VOLATILE_FIELDS.get(f),
                       publication_status="withheld_with_predictor_release")
                for f in fields}
    return documentation

def main():
    contract,pins=verify_original()
    lineage=js(EVIDENCE/"rating_lineage.json")
    assert lineage["confirmed_postcutoff_normalizer"] is True
    assert (RETRO/"predictors.csv").exists() is False
    sources,n,t=check_topology(contract)
    feature_sources=source_components()(contract["predictor_columns"])
    regress_before=subprocess.check_output(["git","--no-optional-locks","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    mac_before=git("rev-parse","HEAD").strip()
    archive_hashes=js(EVIDENCE/"archive_manifest.json")
    doc=js(AUDIT/"topology_audit.json")

    for name in ("bracket_teams.csv","bracket_slots.csv"):
        publish(RETRO/name,sources[name].read_bytes())
    supplied_hashes={name:sha(RETRO/name) for name in ("bracket_teams.csv","bracket_slots.csv")}
    originals={name:sha(source) for name,source in sources.items()}
    assert all(supplied_hashes[k]==originals[k] for k in supplied_hashes)
    outcome_gate=subprocess.run([sys.executable,"-B",str(locked_validator())],cwd=ROOT,capture_output=True,text=True)
    assert outcome_gate.returncode==1 and "Missing intake file: predictors.csv" in outcome_gate.stderr
    ledger=pd.read_csv(EVIDENCE/"target_game_evidence.csv")
    assert ledger.classification.eq("confirmed_administrative").sum()==16
    assert flag(ledger.original_same_day).sum()==51
    metrics=js(EVIDENCE/"sensitivity_manifest.json")
    assert metrics["original_pq_replayed"] and metrics["original_residuals_replayed"]
    prov=dict(historical_source_certified=False,evaluation_type="reconstructed_retrospective",
        evaluation_ready=False,release_status="blocked_confirmed_postcutoff_normalizer",
        intended_schema=contract,announced_topology_verified=True,definition_replay_passed=True,
        reserved_outcomes_used=False,input_sha256=supplied_hashes,
        withheld_input={"predictors.csv":dict(sha256=originals["predictors.csv"],
                             original_relative_path=str(sources["predictors.csv"].relative_to(ROOT)),copied=False)},
        frozen_sha256=pins,prior_audit_sha256=sha(OLD_VALIDATION),feature_sources=feature_sources,
        safety="Do not feed this directory into the forecast generator. No predictor table is released.",
        normalization=lineage,archives=archive_hashes,source_game_ledger_sha256=sha(EVIDENCE/"target_game_evidence.csv"),
        sensitivities_sha256=sha(EVIDENCE/"sensitivity_by_season.csv"),published_topology_documents=doc["documents"],
        limitations=LIMITS,topology_rows={"entrants":n,"slots":t},official_validation_exit_code=outcome_gate.returncode,
        repositories={"regression_head":regress_before,"macfax_head":mac_before},
        reproduction=["backups.py","lineage.py","game_evidence.py","sensitivities.py","finish.py"])
    write_json(RETRO/"provenance.json",prov)
    assert verify_original()[1]==pins and not (OUT/"predictors.csv").exists() and not (RETRO/"predictors.csv").exists()
    assert sha(locked_validator())==js(OLD_VALIDATION)["validation_script_sha256"]
    resolved=dict(research_topology_passed=True,historical_predictor_intake_passed=False,
                  official_validator="Exit 1, missing predictors.csv; publication deliberately withheld.",
                  retrospective_validator="Original validator graph checks passed on safe announced brackets in the separate directory.",
                  available_artifacts_sha256={**supplied_hashes,"provenance.json":sha(RETRO/"provenance.json")},
                  original_drafts_sha256=originals,
                  required_predictor_fields=len(contract["predictor_columns"]),full_intake_available=False)
    write_json(EVIDENCE/"validation_summary.json",resolved)
    print(f"Validated safe bracket inputs ({n} entrants, {t} slots). Official intake and retrospective predictors withheld.")
    print(resolved["official_validator"])

if __name__=="__main__":
    main()
