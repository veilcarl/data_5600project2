"""Compare season counts and exact game identities across three local snapshots."""
import collections
import gzip
import json
import os
import subprocess
from datetime import datetime

from archive_game_payloads import CACHE, PHASE5, archive_rows
from common import CB, RAW, RESULTS, DEVELOPMENT, digest, is_true, publish, read_csv, read_reference, write_csv, write_json

SQL = CB / "scripts/phase5/export_game_metadata.sql"
LIVE = RAW / "macfax/live_game_metadata.csv"
LIVE_META = LIVE.with_suffix(".json")


def cache():
    if not LIVE.exists():
        args = ["psql", "-X", "-w", "-q", "-h", "/var/run/postgresql", "-p", "5432", "-d", "macfax", "-f", str(SQL)]
        source = subprocess.check_output(args, env=dict(os.environ, PGOPTIONS="-c default_transaction_read_only=on"))
        if not source.startswith(b"game_id,season,game_date,"):
            raise ValueError("Live metadata export missing header")
        publish(LIVE, source)
    write_json(LIVE_META, dict(sql_sha256=digest(SQL), file_sha256=digest(LIVE), target="local read-only Unix socket"))


def identity(rows, archive=False):
    return tuple(str(rows[k]) for k in ("season", "date" if archive else "game_date", "home_team_id",
                                        "away_team_id", "home_score", "away_score"))


def main():
    cache()
    live = {row["game_id"]: row for row in read_csv(LIVE)}
    if len(live) != sum(1 for _ in read_csv(LIVE)):
        raise ValueError("Duplicate live game ID")
    archive_ids = {}
    with gzip.open(CACHE, "rt") as file:
        for line in file:
            row = json.loads(line)
            row["array_length"] = len(row.pop("plays") or [])
            archive_ids[row["game_id"]] = row
    archive_source = {(r["source"], r["source_game_id"]): r for r in archive_ids.values()}
    archived_identity = {}
    for row in archive_rows():
        if row["id"] in live:
            archived_identity[row["id"]] = (
                row["season_year"], row["game_date"], row["home_team_id"], row["away_team_id"],
                row["home_score"], row["away_score"],
            )
    cutoffs = read_reference("forecast_cutoffs.json")
    by_year = collections.defaultdict(collections.Counter)
    conflicts = []
    for row in live.values():
        y, game_id = int(row["season"]), row["game_id"]
        counts = by_year[y]
        counts["live_games"] += 1
        live_scoring = int(row["scoring_play_rows"]) > 0
        counts["live_scoring_arrays"] += live_scoring
        counts["live_other_play_arrays"] += any(int(row[k]) > 0 for k in ("plays_rows", "play_by_play_rows", "scoreboard_plays_rows"))
        counts["live_normalized_event_games"] += is_true(row["normalized_scoring_events"])
        old = archive_ids.get(game_id)
        snapshot_identity = archived_identity.get(game_id)
        numeric_id_conflict = bool(snapshot_identity and snapshot_identity != identity(row))
        counts["live_archive_numeric_id_conflicts"] += numeric_id_conflict
        if numeric_id_conflict:
            conflicts.append(dict(season=y, live_game_id=game_id, archive_game_id=game_id,
                                  conflict="numeric_game_id_identity_mismatch"))
        if not old or numeric_id_conflict:
            old = archive_source.get((row["source"], row["source_game_id"]))
            if old and identity(old, True) != identity(row):
                counts["live_archive_provider_identity_conflicts"] += 1
                old = None
            if old:
                counts["live_archive_matched_via_provider"] += 1
        if old:
            counts["live_archive_verified_overlap"] += 1
            counts["live_new_array_on_matched_game"] += live_scoring and not bool(old["array_length"])
            counts["archive_array_missing_in_live"] += bool(old["array_length"]) and not live_scoring
            counts["array_length_differences_on_matched_game"] += bool(old["array_length"]) and live_scoring and int(row["scoring_play_rows"]) != old["array_length"]
        else:
            counts["live_array_outside_archive_match"] += live_scoring

    cutoff_rows = []
    for row in read_csv(PHASE5):
        if not is_true(row["is_home"]) or row["game_date"] != row["selection_sunday_date"]:
            continue
        y = int(row["season"])
        counts = by_year[y]
        counts["legacy_same_day_games"] += 1
        record = live.get(row["game_id"])
        expected = (row["season"], row["game_date"], row["team_id"], row["opp_id"], row["pts"], row["opp_pts"])
        start = forecast = ""
        status = "unverified_completion"
        if record and identity(record) == expected:
            counts["legacy_same_day_with_live_match"] += 1
            start = record["start_time_utc"]
            forecast = cutoffs.get(str(y), {}).get("scheduled_utc", "")
            counts["legacy_same_day_with_start"] += bool(start)
            counts["legacy_same_day_candidate_completion_field"] += is_true(record["possible_completion_field"])
            if start and forecast and datetime.fromisoformat(start) >= datetime.fromisoformat(forecast):
                status = "start_at_or_after_scheduled_cutoff"
                counts["legacy_same_day_start_at_or_after_cutoff"] += 1
        else:
            status = "unmatched_live_identity"
        counts["legacy_same_day_completion_unverified"] += 1
        cutoff_rows.append(dict(season=y, game_id=row["game_id"], date=row["game_date"],
                                home_team_id=row["team_id"], away_team_id=row["opp_id"],
                                start_utc=start, scheduled_forecast_utc=forecast, status=status))
    fields = sorted(set().union(*(set(c) for c in by_year.values())))
    write_csv(RESULTS / "scoring_live_and_cutoff_coverage.csv",
              (dict(season=y, **{k: by_year[y][k] for k in fields}) for y in DEVELOPMENT))
    write_csv(RAW / "macfax/live_archive_conflicts.csv", conflicts,
              ["season", "live_game_id", "archive_game_id", "conflict"])
    write_csv(RAW / "macfax/selection_sunday_timing_review.csv", cutoff_rows)
    write_json(RESULTS / "live_game_metadata_manifest.json",
               dict(live_cache_sha256=digest(LIVE), archive_cache_sha256=digest(CACHE),
                    comparison_scope="Preselection development D1 finals; exact season/date/teams/score identity",
                    completion_status="Completion unverified for all legacy same-day rows"))
    print(dict(sum(by_year.values(), collections.Counter())))


if __name__ == "__main__":
    main()
