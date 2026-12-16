"""Run final predictor-only checks and record a closed intake gate when sources remain unresolved."""
from pathlib import Path
import subprocess
import sys

import numpy as np
import pandas as pd

from common14 import AUDIT, CB, HIST, KEY, OUT, ROOT, anchored, flag, js, load, read_projected, sha, write_json

HERE=Path(__file__).resolve().parent
VALIDATOR=HERE/"phase14b_validate_intake.py"
BLOCKERS=[
    "The legacy Phase 14 contract requires the existing Selection-Sunday date lane. The current MacFax ratings are November 2026 rebuilds and no contemporaneous freeze or complete historical build lineage was found for all five seasons. The pinned interim export identifies and reconciles the original values but does not establish timestamp-level availability.",
    "The local game audits cannot establish final availability before the forecast for all 51 Selection-Sunday-dated games. These rows affect the required legacy raw residual and recent-form values. The conservative no-evidence mask is only a sensitivity for those predictors.",
    "The strict player reconstruction provisionally excludes 16 possible administrative zero-final games. Provider status and timestamp evidence do not establish a complete historical adjudication ledger.",
]

def main():
    contract,pins=anchored()
    ordered=KEY+contract["predictor_columns"]
    a=AUDIT/"unreleased_predictor_candidates.csv"
    b=AUDIT/"unreleased_bracket_teams.csv"
    c=AUDIT/"unreleased_bracket_slots.csv"
    d=pd.read_csv(a,dtype={"team_id":str})
    t=pd.read_csv(b,dtype={"team_id":str})
    s=pd.read_csv(c,dtype={"slot":str,"a":str,"b":str})
    assert list(d)==ordered and list(t)==contract["topology_teams"] and list(s)==contract["topology_slots"]
    assert len(d)==len(t)==340 and len(s)==335
    assert set(d.season)==set(t.season)==set(s.season)==set(HIST)
    assert d.team_id.str.fullmatch(r"[1-9][0-9]*").all()
    p=d.merge(t,on=KEY,validate="one_to_one")
    assert len(p)==340 and p.tournament_seed.eq(p.seed).all()
    assert p.adj_em.notna().all()
    assert not np.isinf(p[contract["predictor_columns"]].to_numpy(float)).any()
    # Exercise the supplied topology check without staging or certifying a release.
    validator=load(VALIDATOR,"phase14b_intake_contract_check")
    for y in HIST:
        assert p.season.eq(y).sum()==68
        validator.graph(t[t.season.eq(y)],s[s.season.eq(y)])
    replay=js(AUDIT/"predictor_audit.json")
    path=js(AUDIT/"topology_audit.json")
    assert replay["frozen_pins"]==pins and replay["development_null_mask_mismatches"]==replay["development_value_mismatches"]==0
    assert path["development_replay_slots"]==1054
    assert path["number_independently_verified"]==5
    missing=d.groupby("season")[contract["predictor_columns"]].agg(lambda x:int(x.isna().sum()))
    ap=read_projected(AUDIT/"ap_poll_validation.csv",["season","edition","complete","national_v3_disagreements"])
    assert flag(ap.complete).all() and ap[ap.edition.eq("week6")].national_v3_disagreements.eq(0).all()
    result=dict(definition_replay_passed=True,announced_topology_verified=True,historical_source_certified=False,
                reserved_outcomes_used=False,official_release_published=False,structural_draft_checks_passed=True,
                limitations=BLOCKERS,fields={str(y):int(p.season.eq(y).sum()) for y in HIST},
                slots={str(y):int(s.season.eq(y).sum()) for y in HIST},missing_by_year=missing.to_dict("index"),
                frozen_sha256=pins,draft_file_sha256={f.name:sha(f) for f in (a,b,c)},
                selected_source_record_sha256={
                    f.name:sha(f) for f in (AUDIT/"predictor_audit.json",AUDIT/"topology_audit.json",
                      AUDIT/"capture_manifest.json",AUDIT/"cutoff_metadata_manifest.json",
                      AUDIT/"documents/2025.pdf",AUDIT/"historical_feature_coverage.csv",
                      AUDIT/"rating_export_precision_audit.csv")},
                rejected_document_policy="Two candidate PDFs with post-tournament metadata were never parsed. Their cached copies and metadata remain local and excluded from every audit or feature source.",
                reproduced_from_project_root=["capture.py","documents.py","reconstruct.py","topology.py","review.py","export_precision.py","finish.py"],
                validation_script_sha256=sha(VALIDATOR))
    files=("predictors.csv","bracket_teams.csv","bracket_slots.csv","provenance.json")
    assert not any((OUT/name).exists() for name in files)
    run=subprocess.run([sys.executable,"-B",str(VALIDATOR)],cwd=ROOT,capture_output=True,text=True)
    assert run.returncode!=0 and "Missing intake file: predictors.csv" in run.stderr
    result["intake_validation"]=dict(exit_code=run.returncode,
             structural_release_gate_passed=False,message="Missing intake file: predictors.csv (withheld pending source certification)")
    assert anchored()[1]==pins
    write_json(AUDIT/"aggregate_validation.json",result)
    print("Verified 340 draft entrant rows and 335 draft slots. Development predictor and topology replay passed.")
    print("Official intake gate remains closed. Supplied validator returned: Missing intake file: predictors.csv.")

if __name__=="__main__":
    main()
