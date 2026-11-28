"""Paths and development-only data access for Phase 5F."""
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

import pandas as pd

HERE = Path(__file__).resolve().parent
CB = HERE.parents[1]
ROOT = CB.parent
V3 = ROOT / "data/processed/champion_checklist_v3.csv"
RELEASE = CB / "data/raw/phase5_expansion_v1"
MANIFEST = CB / "results/phase5_expansion_v1/expansion_manifest.json"
RAW = CB / "data/raw/phase5_integration_v1"
OUT = CB / "results/phase5_integration_v1"
GAMES = CB / "data/raw/phase5_team_games.csv"
KAGGLE = RELEASE / "kaggle/2026"
YEARS = tuple(y for y in range(2005, 2022) if y != 2020)
KEY = ["season", "team_id"]
GRID = (.03, .3, 3.)
LEAD = "P03_raw_trap+top2_unranked"
APFREE = "P05_raw_trap"

sys.path.insert(0, str(CB / "scripts/phase5"))
from common import publish, write_json


def h(path):
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def flag(values):
    return values.astype(str).str.lower().map({"true": True, "false": False, "t": True, "f": False, "1": True, "0": False})


def read(path, fields=None):
    return pd.read_csv(path, usecols=fields, low_memory=False)


def output(path, frame):
    publish(path, frame.to_csv(index=False, lineterminator="\n").encode())


def merge(left, right):
    assert right[KEY].notna().all().all() and not right.duplicated(KEY).any()
    assert not set(left).intersection(right).difference(KEY)
    result = left.merge(right, on=KEY, how="left", validate="one_to_one", sort=False)
    assert result[KEY].equals(left[KEY].reset_index(drop=True))
    return result


def development(frame):
    return frame[frame.season.isin(YEARS)].copy()


def prior_manifest():
    return json.loads(MANIFEST.read_text())


def audit_inputs():
    prior = prior_manifest()
    manifest_rows = prior["canonical_artifacts"]
    for r in manifest_rows:
        path = CB / r["path"]
        assert path.is_file() and path.stat().st_size == r["bytes"] and h(path) == r["sha256"], path
    assert prior["development"] == list(YEARS) and not prior["reserved_outcomes_used"]
    assert h(V3) == prior["modeling_dataset_sha256"]
    assert h(GAMES) == prior["team_game_scope_sha256"]
    schema = read(RELEASE / "derived_table_schemas.csv")
    for r in schema.itertuples():
        assert list(pd.read_csv(RELEASE / r.path, nrows=0)) == r.columns.split("|")
    prior_results = CB / "results/phase5_diagnostics"
    for path in (prior_results/"manifest.json", prior_results/"season_scores.csv", prior_results/"diagnostic_features.csv",
                 CB/"results/phase2/season_scores.csv", CB/"results/phase5_acquired_pilot/season_scores.csv"):
        assert path.is_file()
    return dict(expansion_sha256=h(MANIFEST), expansion_artifacts=len(manifest_rows), schema_tables=len(schema),
                v3_sha256=h(V3), game_scope_sha256=h(GAMES), years=YEARS)


def check_field(frame):
    counts = frame.groupby("season").size().to_dict()
    assert counts == {y: 65 if y <= 2010 else 68 for y in YEARS}
    assert len(frame) == 1070 and not frame.duplicated(KEY).any()


def read_labels(keys):
    frame = development(read(V3, KEY+["made_tournament","champion","made_f4"]))
    frame = frame[flag(frame.made_tournament).eq(True)].drop(columns="made_tournament")
    frame["y"] = flag(frame.pop("champion")).astype(int)
    frame["f4"] = flag(frame.pop("made_f4")).astype(int)
    frame = merge(keys, frame)
    check_field(frame)
    assert frame.groupby("season").y.sum().eq(1).all() and frame.groupby("season").f4.sum().eq(4).all()
    assert frame.y.le(frame.f4).all()
    return frame
