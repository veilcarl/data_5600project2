"""Inspect an edition already provided by the account owner. Offline, allowlisted files only."""
import argparse
import csv
from pathlib import Path

from paths import DEVELOPMENT, OLD, RAW, digest, write_json
from inspect_kaggle_tables import TABLES, inspect

IDS={"MTeams.csv":{"TeamID","TeamName","FirstD1Season","LastD1Season"},
     "MTeamSpellings.csv":{"TeamNameSpelling","TeamID"}}


def check_ids(directory):
    found={}
    for filename,schema in IDS.items():
        paths=list(directory.rglob(filename))
        if len(paths)!=1:
            found[filename]={"status":"absent" if not paths else "multiple_stages"}
            continue
        path=paths[0]
        with path.open(newline="",encoding="utf-8-sig") as source:
            reader=csv.DictReader(source)
            if not schema.issubset(reader.fieldnames or []):
                found[filename]={"status":"unexpected_schema"}
                continue
            count=sum(1 for _ in reader)
        found[filename]={"status":"inspected","rows":count,"sha256":digest(path)}
    return found


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition",choices=["2021","2026"])
    parser.add_argument("stage")
    args=parser.parse_args()
    base=(OLD/"kaggle"/args.edition).resolve()
    stage=(base/args.stage).resolve()
    if not stage.is_relative_to(base) or not stage.is_dir():
        parser.error("Supply a permitted edition in a private local directory and choose one stage.")
    tables=inspect(stage)|check_ids(stage)
    write_json(RAW/"kaggle"/args.edition/"inspection"/(stage.name+".json"),dict(edition=args.edition,
        stage=stage.name,years=list(DEVELOPMENT),tables=tables,outcome_files_read=False,
        next_review="Verify team aliases to season-specific MacFax IDs; validate announcements, intervals and exceptions."))


if __name__=="__main__":
    main()
