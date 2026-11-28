"""Shared paths and protected outputs for the versioned Phase 5 expansion."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "phase5"))
from common import CB, ROOT, DEVELOPMENT, V3, digest, is_true, read_csv, write_csv, write_json

VERSION = "phase5_expansion_v1"
RAW = CB / "data/raw" / VERSION
RESULTS = CB / "results" / VERSION
REFERENCE = CB / "data/phase5" / VERSION
OLD = CB / "data/raw/phase5"
GAMES = CB / "data/raw/phase5_team_games.csv"
BUDGET = 2 * 1024 ** 3


def budget():
    used = sum(p.stat().st_size for p in RAW.rglob("*") if p.is_file())
    if used > BUDGET:
        raise RuntimeError(f"Phase 5 workspace exceeds the 2 GiB budget: {used} bytes")
    return used


def atomic_file(path, build):
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            build(file, temporary)
            file.flush()
            budget()
            os.link(temporary, path)
        finally:
            temporary.unlink()


def paragraphs(path):
    return json.loads(path.read_text(encoding="utf-8"))


def year_options(argument):
    return DEVELOPMENT if not argument else tuple(sorted(set(argument)))


def team_index():
    return {(int(r["season"]), r["team_id"]): r["conference"] for r in read_csv(V3)
            if int(r["season"]) in DEVELOPMENT}
