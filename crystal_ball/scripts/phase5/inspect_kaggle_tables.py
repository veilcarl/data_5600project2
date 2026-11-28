"""Summarize only approved, locally supplied Kaggle input tables. This script does no networking."""
import argparse
import csv
import json
from pathlib import Path

from common import RAW, DEVELOPMENT, digest

TABLES = {
    "MTeamCoaches.csv": {"Season", "TeamID", "FirstDayNum", "LastDayNum", "CoachName"},
    "MConferenceTourneyGames.csv": {"Season", "ConfAbbrev", "DayNum", "WTeamID", "LTeamID"},
    "MSeasons.csv": {"Season", "DayZero", "RegionW", "RegionX", "RegionY", "RegionZ"},
    "MNCAATourneySeeds.csv": {"Season", "Seed", "TeamID"},
    "MNCAATourneySlots.csv": {"Season", "Slot", "StrongSeed", "WeakSeed"},
}


def inspect(directory):
    summary = {}
    for filename, fields in TABLES.items():
        choices = list(directory.rglob(filename))
        if len(choices) != 1:
            summary[filename] = {"status": "absent" if not choices else "multiple_editions_or_stages"}
            continue
        path = choices[0]
        totals = dict.fromkeys(DEVELOPMENT, 0)
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            if not fields <= set(reader.fieldnames or ()):
                summary[filename] = {"status": "unexpected_schema"}
                continue
            for row in reader:
                year = int(row["Season"])
                if year in totals:
                    totals[year] += 1
        summary[filename] = dict(status="inspected", sha256=digest(path), development_rows=totals)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", choices=["2021", "2026"])
    parser.add_argument("stage_dir", help="Subdirectory within the ignored Kaggle edition cache")
    args = parser.parse_args()
    base = (RAW / "kaggle" / args.edition).resolve()
    folder = (base / args.stage_dir).resolve()
    if not folder.is_relative_to(base) or not folder.is_dir():
        parser.error("Use an authorized local stage directory inside the ignored Kaggle cache")
    print(json.dumps(inspect(folder), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
