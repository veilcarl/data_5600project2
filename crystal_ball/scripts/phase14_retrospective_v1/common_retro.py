"""Read the prior predictor release without changing it or its official intake location."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"phase14_historical_v1"))
from common14 import AUDIT, CB, HIST, KEY, OUT, ROOT, anchored, flag, js, metadata_sql, output, publish, read_projected, sha, v3, write_json

RETRO=CB/"data/raw/phase14_retrospective_inputs_v1"
EVIDENCE=RETRO/"audit"
MACFAX=ROOT.parent/"macfax"
ORIGINAL_FILES={
    "predictors.csv":"unreleased_predictor_candidates.csv",
    "bracket_teams.csv":"unreleased_bracket_teams.csv",
    "bracket_slots.csv":"unreleased_bracket_slots.csv",
}
OLD_VALIDATION=AUDIT/"aggregate_validation.json"
DATE={2022:"2022-03-13",2023:"2023-03-12",2024:"2024-03-17",2025:"2025-03-16",2026:"2026-03-15"}

def verify_original():
    contract,pins=anchored()
    prior=js(OLD_VALIDATION)
    assert prior["frozen_sha256"]==pins
    assert prior["definition_replay_passed"] and prior["announced_topology_verified"]
    for f in ORIGINAL_FILES.values():
        assert sha(AUDIT/f)==prior["draft_file_sha256"][f],f
    for f in ORIGINAL_FILES.keys()|{"provenance.json"}:
        assert not (OUT/f).exists(),f
    return contract,pins
