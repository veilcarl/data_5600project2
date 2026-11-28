"""Capture immutable per-season scoring arrays from two local snapshots."""
import argparse
import contextlib
import gzip
import json
import os
import subprocess
import tempfile

from paths import DEVELOPMENT, OLD, RAW, atomic_file, budget, digest, paragraphs, write_json, year_options
from archive_game_payloads import ARCHIVE, archive_rows, copy_unescape

DEST = RAW / "scoring"
SQL = __import__("pathlib").Path(__file__).with_name("scoring.sql")


def checksum(path):
    if not path.exists():
        return False
    meta = path.with_suffix(".manifest.json")
    if not meta.exists() or paragraphs(meta)["sha256"] != digest(path):
        raise ValueError(f"Incomplete or changed cache: {path.name}")
    if path.parent.name == "live" and paragraphs(meta)["sql_sha256"] != digest(SQL):
        raise ValueError(f"Changed SQL for {path.name}")
    return True


def archive_record(row):
    raw = json.loads(copy_unescape(row["raw_json"])) if row["raw_json"] != r"\N" else {}
    raw = raw or {}
    competition = ((raw.get("_raw") or {}).get("competitions") or [{}])[0]
    return dict(season=int(row["season_year"]), game_id=row["id"], date=row["game_date"],
                source=row["source"], source_game_id=row["source_game_id"],
                home_team_id=row["home_team_id"], away_team_id=row["away_team_id"],
                home_score=row["home_score"], away_score=row["away_score"],
                period_count=row["period_count"], scoreboard=competition.get("competitors"),
                home_provider=(raw.get("home") or {}).get("id"), away_provider=(raw.get("away") or {}).get("id"),
                plays=raw.get("scoringPlays"), venue=competition.get("venue"),
                scheduled_start=(raw.get("_raw") or {}).get("date"))


def archive(years, scope):
    todo = {y: DEST / f"archive/{y}.jsonl.gz" for y in years}
    todo = {y: path for y, path in todo.items() if not checksum(path)}
    if not todo:
        return
    rows = dict.fromkeys(todo, 0)
    with contextlib.ExitStack() as stack:
        streams, parts = {}, {}
        for y, path in todo.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            file = stack.enter_context(tempfile.NamedTemporaryFile(dir=path.parent))
            parts[y] = file
            streams[y] = stack.enter_context(gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0))
        for row in archive_rows():
            y = int(row["season_year"])
            if (y not in todo or row["status"] != "final" or row["game_date"] > scope[y]
                    or r"\N" in (row["home_score"], row["away_score"])):
                continue
            rec = archive_record(row)
            streams[y].write((json.dumps(rec, separators=(",", ":")) + "\n").encode())
            rows[y] += 1
        for y, out in streams.items():
            out.close()
            parts[y].flush()
        budget()
        archive_hash = digest(ARCHIVE)
        for y, path in todo.items():
            if not rows[y]:
                raise ValueError(f"No archive rows for {y}")
            os.link(parts[y].name, path)
            write_json(path.with_suffix(".manifest.json"), dict(season=y, rows=rows[y], sha256=digest(path),
                       source_sha256=archive_hash, source="October 30 offline archive"))


def live(year):
    path = DEST / f"live/{year}.jsonl.gz"
    if checksum(path):
        return
    rows = 0

    def capture(file, _):
        nonlocal rows
        cmd = ["psql", "-X", "-w", "-qAt", "-h", "/var/run/postgresql", "-p", "5432", "-d", "macfax",
               "-v", f"season={year}", "-f", str(SQL)]
        env = dict(os.environ, PGOPTIONS="-c default_transaction_read_only=on")
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, env=env) as db:
            with gzip.GzipFile(fileobj=file, mode="wb", filename="", mtime=0) as out:
                for line in db.stdout:
                    rec = json.loads(line)
                    if rec["season"] != year:
                        raise ValueError("Unexpected season in local snapshot")
                    out.write(line)
                    rows += 1
            if db.wait() or not rows:
                raise RuntimeError(f"Read-only extraction failed for {year}")

    atomic_file(path, capture)
    write_json(path.with_suffix(".manifest.json"), dict(season=year, rows=rows, sha256=digest(path),
               sql_sha256=digest(SQL), source="authorized live MacFax local Unix socket, explicit rollback"))


def payloads(path):
    with gzip.open(path, "rt") as file:
        for line in file:
            yield json.loads(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", nargs="+", type=int, choices=DEVELOPMENT)
    args = parser.parse_args()
    from paths import GAMES, read_csv
    scope = {int(r["season"]): r["selection_sunday_date"] for r in read_csv(GAMES)}
    years = year_options(args.seasons)
    archive(years, scope)
    for y in years:
        live(y)


if __name__ == "__main__":
    main()
