"""Read extra cutoff metadata and record what it can establish."""
from pathlib import Path

import pandas as pd
from common14 import AUDIT, flag, metadata_sql, output, publish, sha, write_json

HERE=Path(__file__).resolve().parent

def main():
    query=HERE/"cutoff_review.sql"
    raw=AUDIT/"cutoff_metadata_review.csv"
    if not raw.exists():
        payload=metadata_sql(query)
        assert payload.startswith(b"season,")
        publish(raw,payload)
    d=pd.read_csv(raw,dtype={"game_id":str},low_memory=False)
    assert d.game_date.le(d.selection_sunday_date).all()
    same=flag(d.same_day)
    zero=flag(d.possible_administrative_zero)
    update_date=pd.to_datetime(d.updated_at,format="mixed",utc=True).dt.strftime("%Y-%m-%d")
    status=d.provider_status.astype("string").fillna("")+" "+d.provider_status_detail.astype("string").fillna("")
    # Late imports and provider labels are not authoritative time-of-final evidence.
    matched=d.assign(same_day=same,possible_administrative_zero=zero,
        update_precedes_selection_date=same&update_date.lt(d.selection_sunday_date),
        same_day_status_present=same&status.str.strip().ne(""),
        administrative_provider_status=zero&status.str.contains("forfeit|no.contest|cancel",case=False,regex=True))
    grouped=matched.groupby("season",as_index=False).agg(same_day=("same_day","sum"),
        probable_zero_finals=("possible_administrative_zero","sum"),
        same_day_final_row_last_updated_before_date=("update_precedes_selection_date","sum"),
        same_day_provider_status_available=("same_day_status_present","sum"),
        administrative_provider_status=("administrative_provider_status","sum"))
    output(AUDIT/"cutoff_metadata_summary.csv",grouped)
    write_json(AUDIT/"cutoff_metadata_manifest.json",dict(
        sql_sha256=sha(query),extract_sha256=sha(raw),
        timing_evidence="Database update provenance and provider game status. These are not official final-availability timestamps.",
        scoped="Date-bounded pre-tournament game metadata only, with no later games or scores exported.",
        individual_rows=len(d)))

if __name__=="__main__":
    main()
