"""Snapshot matching team boxes for player validation and in-memory ratings."""
import argparse
import gzip
import os
import subprocess
from pathlib import Path

from paths import RAW, atomic_file, digest, paragraphs, write_json

DEST=RAW/"team_boxes"
SQL=Path(__file__).with_suffix(".sql")


def export(year):
    path=DEST/f"{year}.csv.gz"
    m=DEST/f"{year}.json"
    if path.exists() and m.exists():
        if paragraphs(m)["sha256"]!=digest(path) or paragraphs(m)["sql_sha256"]!=digest(SQL):
            raise ValueError(f"Mismatched cached team snapshot {year}")
        return
    rows=0

    def capture(file, temporary):
        nonlocal rows
        args=["psql","-X","-w","-q","-h","/var/run/postgresql","-p","5432","-d","macfax",
              "-v",f"season={year}","-f",str(SQL)]
        with subprocess.Popen(args,stdout=subprocess.PIPE,
                              env=dict(os.environ,PGOPTIONS="-c default_transaction_read_only=on")) as db:
            with gzip.GzipFile(fileobj=file, filename="",mtime=0,mode="wb") as output:
                for lineno,line in enumerate(db.stdout):
                    if lineno==0 and not line.startswith(b"season,game_id,game_date,"):
                        raise ValueError(f"Unexpected team CSV header for {year}")
                    output.write(line)
                    rows=lineno
            if db.wait() or not rows:
                raise ValueError(f"Local read-only team export failed for {year}")
    atomic_file(path,capture)
    write_json(m,dict(season=year,rows=rows,sha256=digest(path),sql_sha256=digest(SQL),
                      source="authorized live local PostgreSQL read-only snapshot"))


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--seasons",nargs="+",type=int,choices=range(2005,2022))
    for year in sorted(set(arg.parse_args().seasons or range(2005,2022))):
        export(year)


if __name__=="__main__":
    main()
