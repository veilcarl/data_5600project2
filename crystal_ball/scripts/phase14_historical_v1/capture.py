"""Capture local game/rating/player inputs without reading any postseason results."""
import gzip
from pathlib import Path
from common14 import AUDIT, anchored, metadata_sql, publish, sha, write_json

def main():
    _,pins=anchored()
    root=Path(__file__).resolve().parent
    captures={}
    for name in ("ratings","games","players"):
        sql=root/f"{name}.sql"
        path=AUDIT/"captures"/f"{name}.csv.gz"
        if not path.exists():
            payload=metadata_sql(sql)
            assert payload.startswith(b"season,") and payload.count(b"\n")>5
            publish(path,gzip.compress(payload,compresslevel=5,mtime=0))
        captures[name]=dict(sha256=sha(path),sql_sha256=sha(sql),bytes=path.stat().st_size)
    write_json(AUDIT/"capture_manifest.json",dict(inputs=captures,frozen=pins,
                database_transactions="Local PostgreSQL repeatable-read and read-only. Source dates are inclusive Selection Sunday.",
                no_tournament_results_selected=True))

if __name__=="__main__":
    main()
