"""Paths, protected local outputs, and season-specific team joins for Phase 5."""
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CB = ROOT / "crystal_ball"
RAW = CB / "data/raw/phase5"
REFERENCE = CB / "data/phase5/reference"
RESULTS = CB / "results/phase5_acquisition"
DEVELOPMENT = tuple(y for y in range(2005, 2022) if y != 2020)
V3 = ROOT / "data/processed/champion_checklist_v3.csv"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def publish(path, data):
    """Publish atomically and retain existing outputs on resume."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Existing output differs: {path.relative_to(CB)}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.link(temp, path)
        finally:
            temp.unlink()


def write_json(path, payload):
    publish(path, (json.dumps(payload, sort_keys=True, indent=2) + "\n").encode())


def write_csv(path, rows, fields=None):
    rows = list(rows)
    if fields is None:
        if not rows:
            raise ValueError(f"No schema for empty result: {path}")
        fields = list(rows[0])
    result = io.StringIO(newline="")
    writer = csv.DictWriter(result, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    publish(path, result.getvalue().encode())


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def read_reference(name):
    return json.loads((REFERENCE / name).read_text(encoding="utf-8"))


def is_true(value):
    return str(value).lower() in {"t", "true", "1"}


def normalized(name):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", name).encode(
        "ascii", "ignore").decode().lower())


class TeamIndex:
    def __init__(self):
        self.by_year = defaultdict(list)
        self.names = defaultdict(set)
        self.aliases = read_reference("team_aliases.json")
        for row in read_csv(V3):
            year = int(row["season"])
            if year in DEVELOPMENT:
                self.by_year[year].append(row)
                for name in row["team"], row["team_slug"]:
                    self.names[year, normalized(name)].add(row["team_id"])

    def resolve(self, year, name):
        key = normalized(name)
        alias = self.aliases.get(str(year), {}).get(key) or self.aliases.get("all", {}).get(key)
        ids = self.names[year, normalized(alias or name)]
        if len(ids) != 1:
            raise ValueError(f"Unresolved team: {year} {name!r} candidates={sorted(ids)}")
        return next(iter(ids))


def read_evidence(name):
    return json.loads((RAW / "evidence" / name).read_text(encoding="utf-8"))
