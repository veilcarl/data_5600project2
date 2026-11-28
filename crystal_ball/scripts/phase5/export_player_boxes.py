"""Export locally, one independently resumable read-only season at a time."""
import argparse
import csv
import gzip
import os
import subprocess
import tempfile

from common import CB, RAW, digest, read_reference, write_json


SQL = CB / "scripts/phase5/export_player_boxes.sql"
DEST = RAW / "macfax/player_boxes"


def export_season(season, forecast):
    path = DEST / f"{season}.csv.gz"
    meta = DEST / f"{season}.json"
    inputs = dict(sql_sha256=digest(SQL), forecast_utc=forecast, season=season)
    if path.exists() and meta.exists():
        import json
        info = json.loads(meta.read_text())
        if any(info[k] != v for k, v in inputs.items()) or info["sha256"] != digest(path):
            raise ValueError(f"Conflicting cached export for {season}")
        return info
    if path.exists() != meta.exists():
        raise ValueError(f"Incomplete cache for {season}; preserve it for inspection before retrying")
    args = ["psql", "-X", "-w", "-q", "-h", "/var/run/postgresql", "-p", "5432", "-d", "macfax",
            "-v", f"season={season}", "-v", f"forecast_utc={forecast}", "-f", str(SQL)]
    env = dict(os.environ, PGOPTIONS="-c default_transaction_read_only=on")
    DEST.mkdir(parents=True, exist_ok=True)
    rows = 0
    with tempfile.NamedTemporaryFile(dir=DEST, delete=False) as tmp:
        partial = tmp.name
        try:
            with subprocess.Popen(args, stdout=subprocess.PIPE, text=True, env=env) as db:
                with gzip.GzipFile(fileobj=tmp, filename="", mode="wb", mtime=0) as compressed:
                    for line_number, line in enumerate(db.stdout):
                        if line_number == 0 and not line.startswith("season,game_id,game_date,"):
                            db.kill()
                            raise ValueError(f"Unexpected export format for {season}")
                        compressed.write(line.encode())
                if db.wait():
                    raise RuntimeError(f"Read-only PostgreSQL export failed for {season}")
            tmp.flush()
            with gzip.open(partial, "rt", newline="") as supplied:
                rows = sum(1 for row in csv.DictReader(supplied) if row["season"] == str(season))
            if not rows:
                raise ValueError(f"No export rows for {season}")
            os.link(partial, path)
        finally:
            os.unlink(partial)
    info = dict(inputs, rows=rows, bytes=path.stat().st_size, sha256=digest(path))
    write_json(meta, info)
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", type=int, nargs="+", default=range(2005, 2022))
    args = parser.parse_args()
    cutoffs = read_reference("forecast_cutoffs.json")
    for season in args.seasons:
        if not 2005 <= season <= 2021:
            parser.error("Player-box export is limited to development and 2020 continuity history")
    for season in sorted(set(args.seasons)):
        info = export_season(season, cutoffs.get(str(season), {}).get("scheduled_utc", ""))
        print(f"{season}: {info['rows']} rows, {info['bytes']} gzip bytes", flush=True)


if __name__ == "__main__":
    main()
