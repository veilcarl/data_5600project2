"""Stream a single game table from an offline archive, with no PostgreSQL target."""
import collections
import csv
import gzip
import json
import re
import subprocess
import tempfile
from pathlib import Path

from common import RAW, ROOT, CB, DEVELOPMENT, digest, is_true, read_csv, write_csv, write_json

ARCHIVE = ROOT / "data/raw/macfax.dump"
PHASE5 = CB / "data/raw/phase5_team_games.csv"
CACHE = RAW / "macfax/archive_scoring_candidates.jsonl.gz"
CONFERENCE = RAW / "macfax/conference_candidates.csv"
ESCAPES = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "\\": "\\"}

# Date windows bound the audit workload. A matching date is never classification evidence.
WINDOWS = {2005: ("2005-03-05", "2005-03-14"),
           2013: ("2013-03-01", "2013-03-13"),
           2021: ("2021-03-01", "2021-03-15")}


def copy_unescape(text):
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[1]), text)


def archive_rows():
    args = ["pg_restore", "--data-only", "--table=core_game", "--file=-", str(ARCHIVE)]
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as run:
        fields = None
        for line in run.stdout:
            if line.startswith("COPY public.core_game "):
                fields = line.split("(", 1)[1].split(")", 1)[0].split(", ")
            elif fields and line == "\\.\n":
                fields = None
            elif fields:
                yield dict(zip(fields, line.rstrip("\n").split("\t"), strict=True))
        if run.wait():
            raise ValueError("Failed to stream archive game table")


def extract():
    import os

    denominators = {row["game_id"]: row for row in read_csv(PHASE5) if is_true(row["is_home"])}
    if len(denominators) != 81926:
        raise ValueError("Unexpected Phase 5 game universe")
    counts = collections.defaultdict(collections.Counter)
    for row in denominators.values():
        counts[int(row["season"])]["phase5_games"] += 1
    by_conference = []
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE.parent, delete=False) as tmp:
        try:
            with gzip.GzipFile(fileobj=tmp, filename="", mode="wb", mtime=0) as out:
                for row in archive_rows():
                    recent = denominators.get(row["id"])
                    valid_identity = False
                    if recent:
                        c = counts[int(recent["season"])]
                        c["id_matches"] += 1
                        valid_identity = (row["season_year"], row["game_date"], row["home_team_id"],
                                          row["away_team_id"], row["home_score"], row["away_score"]) == (
                            recent["season"], recent["game_date"], recent["team_id"], recent["opp_id"],
                            recent["pts"], recent["opp_pts"])
                        if valid_identity:
                            c["verified_archive_games"] += 1
                    year, day = int(row["season_year"]), row["game_date"]
                    conf_case = year in WINDOWS and WINDOWS[year][0] <= day <= WINDOWS[year][1]
                    if not (valid_identity or conf_case) or row["raw_json"] == r"\N":
                        continue
                    raw = json.loads(copy_unescape(row["raw_json"])) or {}
                    scoreboard = raw.get("_raw") or {}
                    competition = (scoreboard.get("competitions") or [{}])[0]
                    plays = raw.get("scoringPlays")
                    has_array = isinstance(plays, list) and bool(plays)
                    ids = {p["homeAway"]: (p.get("team") or {}).get("id")
                           for p in competition.get("competitors", []) if p.get("homeAway") in {"home", "away"}}
                    home = (raw.get("home") or {}).get("id")
                    away = (raw.get("away") or {}).get("id")
                    headline = " | ".join(n.get("headline", "") for n in competition.get("notes", []))
                    payload = dict(season=year, game_id=row["id"], date=day,
                                   source=row["source"], source_game_id=row["source_game_id"],
                                   home_team_id=row["home_team_id"], away_team_id=row["away_team_id"],
                                   home_provider_id=str(ids.get("home") or home or ""),
                                   away_provider_id=str(ids.get("away") or away or ""),
                                   home_score=row["home_score"], away_score=row["away_score"],
                                   period_count=row["period_count"], status=row["status"],
                                   name=scoreboard.get("name", ""),
                                   tournament_id=competition.get("tournamentId"), headline=headline)
                    if valid_identity:
                        c["raw_json_games"] += 1
                        c["nonempty_scoring_arrays"] += int(has_array)
                        c[f'{row["source"]}_archive_games'] += 1
                        c[f'{row["source"]}_nonempty_arrays'] += int(has_array)
                        payload_for_scoring = dict(payload, plays=plays if has_array else None,
                                                   went_to_ot=is_true(recent["went_to_ot"]),
                                                   cutoff_day=day == recent["selection_sunday_date"])
                        line = json.dumps(payload_for_scoring, ensure_ascii=False, separators=(",", ":"))
                        out.write((line + "\n").encode())
                    if conf_case:
                        by_conference.append(payload)
            tmp.flush()
            if CACHE.exists():
                if digest(CACHE) != digest(Path(tmp.name)):
                    raise ValueError("Archive cache differs from existing output")
            else:
                os.link(tmp.name, CACHE)
        finally:
            os.unlink(tmp.name)
    split_columns = sorted(set().union(*[set(counter) for counter in counts.values()]))
    coverage = [dict(season=year, **{key: counts[year][key] for key in split_columns}) for year in DEVELOPMENT]
    write_csv(CONFERENCE, by_conference)
    write_csv(CB / "results/phase5_acquisition/scoring_archive_season_coverage.csv", coverage)
    write_json(RAW / "archive_cache_manifest.json", dict(archive_sha256=digest(ARCHIVE),
               phase5_export_sha256=digest(PHASE5), scoring_cache_sha256=digest(CACHE),
               conference_cache_sha256=digest(CONFERENCE)))


if __name__ == "__main__":
    extract()
