"""Pinned Phase 6 paths, release validation and season-filtered input access."""
import csv
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CB = HERE.parents[1]
ROOT = CB.parent
sys.path.insert(1, str(CB/"scripts/phase5_integration_v1"))
from settings import GRID, KEY, KAGGLE, RELEASE, YEARS, check_field, h, load, output, read, write_json, publish

PRIVATE = CB/"data/raw/phase6_bracket_v1"
OUT = CB/"results/phase6_bracket_v1"
OLD = CB/"results/phase5_integration_v1"
OLD_PRIVATE = CB/"data/raw/phase5_integration_v1"
SOURCE = CB/"data/raw/phase5/kaggle/2026"
P5_MANIFEST = OLD/"phase5f_manifest.json"
P5_EXPANSION = CB/"results/phase5_expansion_v1/expansion_manifest.json"
P5_PREDICTORS = OLD_PRIVATE/"development_predictors.csv"
RESTRICTED_YEARS = (2005,2009,2011,2012,2013,2016,2017,2018,2019,2021)
RETROSPECTIVE_YEARS = tuple(y for y in YEARS if y not in RESTRICTED_YEARS)
GUARD_YEARS = tuple(y for y in YEARS if y != 2021)
ARCHIVE = {
    "CB-01":"P03_raw_trap+top2_unranked",
    "CB-02":"P03_raw_trap+top2_unranked__pq_depth",
    "CB-03":"P03_raw_trap+top2_unranked__conf_title",
    "CB-04":"P03_raw_trap+top2_unranked__massey_bal_top_5_share",
    "CB-05":"P05_raw_trap",
    "CB-06":"P15_raw_recent",
    "CB-07":"snap_C_trap",
    "CB-08":"B12_ridge",
}
STAGES = ("r64","r32","s16","e8","f4","final","champion")
STAGE_TOTALS = (64,32,16,8,4,2,1)
RAW_SOURCES = ("MSeasons.csv","MNCAATourneySeeds.csv","MNCAATourneySlots.csv","MNCAATourneyCompactResults.csv")
PRIVATE.mkdir(parents=True,exist_ok=True)
os.environ["MPLCONFIGDIR"]=str(PRIVATE/"mpl_cache")


def js(path):
    return json.loads(path.read_text())


def restrict_rows(path, seasons=YEARS):
    """Parse the season field first. No reserved outcome fields are decoded."""
    allowed = set(seasons)
    assert allowed and allowed <= set(YEARS)
    with path.open(newline="", encoding="utf-8-sig") as stream:
        names = next(csv.reader([next(stream)]))
        assert names[0].lower() == "season", path
        for line in stream:
            if int(line.split(",",1)[0]) in allowed:
                values = next(csv.reader([line]))
                assert len(names)==len(values), path
                yield dict(zip(names,values,strict=True))


def verify_inputs():
    manifest=js(P5_MANIFEST)
    assert manifest["years"]==list(YEARS) and not manifest["reserved_outcomes_used"]
    checked=[]
    for bundle in manifest["artifacts"].values():
        for entry in bundle:
            path=CB/entry["path"]
            assert path.stat().st_size==entry["bytes"] and h(path)==entry["sha256"],path
            checked.append(entry)
    expansion=js(P5_EXPANSION)
    assert h(P5_EXPANSION)==manifest["expansion_sha256"]
    paths=[KAGGLE/f"bracket_{f}.csv" for f in ("teams","slots","seed_paths")]
    paths += [KAGGLE/"team_crosswalk.csv", CB/"results/phase5_expansion_v1/kaggle_bracket_validation.csv",
              CB/"results/phase5_expansion_v1/announced_bracket_coverage.csv"]
    indexed={r["path"]:r for r in expansion["canonical_artifacts"]}
    for p in paths:
        record=indexed[str(p.relative_to(CB))]
        assert p.stat().st_size==record["bytes"] and h(p)==record["sha256"],p
    # Integrity check only for the outcome file. Ingestion separately filters before decoding.
    local=read(KAGGLE/"dataset_file_inventory.csv")
    outcome_inputs=[]
    for f in RAW_SOURCES:
        record=local[local["file"].eq(f)].iloc[0]
        assert h(SOURCE/f)==record.sha256,f
        outcome_inputs.append(dict(path=str((SOURCE/f).relative_to(CB)),sha256=record.sha256))
    data=read(P5_PREDICTORS)
    check_field(data)
    assert h(P5_PREDICTORS)==js(OLD/"frozen_inventory.json")["predictors_sha256"]
    assert h(OLD/"feature_dictionary.csv")==js(OLD/"frozen_inventory.json")["dictionary_sha256"]
    report=dict(phase5f_artifacts=len(checked),phase5f_manifest_sha256=h(P5_MANIFEST),
                expansion_manifest_sha256=h(P5_EXPANSION),selected_expansion_artifacts=[indexed[str(p.relative_to(CB))] for p in paths],
                pinned_kaggle_files=outcome_inputs,development=list(YEARS),rows=len(data),labels_not_in_predictors=True)
    write_json(OUT/"input_manifest.json",report)
    return report


def portfolio():
    old=js(OLD/"frozen_inventory.json")["specs"]
    result={}
    for name,label in ARCHIVE.items():
        item=old["B12_fixed" if name=="CB-08" else label]
        result[name]=dict(source_model=label,columns=item["columns"],mode="tuned_B12" if name=="CB-08" else "fixed",
                          preprocess=item["preprocess"],fixed_C=None if name=="CB-08" else .3)
    return result
