"""Check independent polls against current MacFax, and audit archival tip times."""
import collections
import os
import subprocess
from datetime import datetime

from common import CB, ROOT, RAW, RESULTS, DEVELOPMENT, TeamIndex, is_true, publish, read_csv, read_reference, write_csv


def week6():
    cache = RAW / "macfax/legacy_week6_ranks.csv"
    if not cache.exists():
        sql = CB / "scripts/phase5/export_week6_audit.sql"
        args = ["psql", "-X", "-w", "-q", "-h", "/var/run/postgresql", "-p", "5432", "-d", "macfax", "-f", str(sql)]
        content = subprocess.check_output(args, env=dict(os.environ, PGOPTIONS="-c default_transaction_read_only=on"))
        if not content.startswith(b"season,team_id,ap_poll_week6"):
            raise ValueError("Unexpected MacFax rank export")
        publish(cache, content)
    legacy_rows = list(read_csv(cache))
    legacy = {(int(r["season"]), r["team_id"]): int(r["ap_poll_week6"]) for r in legacy_rows}
    if len(legacy) != len(legacy_rows):
        raise ValueError("MacFax rank export has nonunique snapshots")
    ap = {(int(r["season"]), r["team_id"]): r for r in read_csv(RAW / "processed/ap_polls.csv") if r["kind"] == "week6"}
    rows = []
    for year in DEVELOPMENT:
        keys = {k for k in ap.keys() | legacy.keys() if k[0] == year}
        mismatch = sum(legacy.get(k) != (int(ap[k]["rank"]) if k in ap and ap[k]["rank"] else None) for k in keys)
        rows.append(dict(season=year, database_ranked=sum(k in legacy for k in keys),
                         independent_ranked=sum(k in ap and bool(ap[k]["rank"]) for k in keys),
                         validated_unranked=sum(k in ap and ap[k]["ranking_status"]=="unranked" for k in keys),
                         unresolved_completeness=sum(k in ap and ap[k]["ranking_status"]=="source_incomplete" for k in keys),
                         database_rank_mismatch=mismatch))
    write_csv(RESULTS / "week6_live_verification.csv", rows)


def counts_before_forecast(scheduled_start, forecast):
    if not forecast or not scheduled_start:
        return "time_comparison_unavailable"
    if datetime.fromisoformat(scheduled_start) >= datetime.fromisoformat(forecast):
        return "scheduled_at_or_after_forecast"
    return "scheduled_before_forecast_unverified_completion"


def selection_timing():
    cutoff = read_reference("forecast_cutoffs.json") | read_reference("broadcast_timing_evidence.json")
    audit = {r["game_id"]: r for r in read_csv(RAW / "macfax/selection_sunday_timing_review.csv")}
    tipoffs = collections.defaultdict(set)
    for game in read_csv(ROOT / "data/raw/team_games_rows.csv"):
        if game["game_id"] in audit and game["start_utc"]:
            row = audit[game["game_id"]]
            if game["season"] == row["season"] and game["game_date"] == row["date"] and {
                    game["team_id"], game["opp_id"]} == {row["home_team_id"], row["away_team_id"]}:
                tipoffs[game["game_id"]].add(game["start_utc"])
    index = TeamIndex()
    entrants = {y: {r["team_id"] for r in index.by_year[y] if is_true(r["made_tournament"])} for y in DEVELOPMENT}
    by_season = collections.defaultdict(collections.Counter)
    affected = collections.defaultdict(set)
    examples = []
    for key, row in audit.items():
        y = int(row["season"])
        c = by_season[y]
        source = tipoffs.get(key, set())
        found = next(iter(source)) if len(source) == 1 else ""
        forecast = cutoff.get(str(y), {}).get("scheduled_utc", "")
        status = counts_before_forecast(found, forecast)
        c["legacy_same_day_games"] += 1
        c["archive_scheduled_start_available"] += bool(found)
        c["games_with_documented_forecast_start"] += bool(forecast)
        c["scheduled_at_or_after_forecast"] += status == "scheduled_at_or_after_forecast"
        c["completion_unverified"] += 1
        impacted = entrants[y] & {row["home_team_id"], row["away_team_id"]}
        c["games_with_any_tournament_entrant"] += bool(impacted)
        affected[y].update(impacted)
        examples.append(dict(season=y, game_id=key, stored_date=row["date"],
                             legacy_start_utc=found, scheduled_forecast_utc=forecast, timing_status=status,
                             completion_status="unverified", bracket_entrant_sides=len(impacted)))
    write_csv(RAW / "processed/selection_sunday_start_comparison.csv", examples)
    fields = sorted(set().union(*(set(c) for c in by_season.values())))
    write_csv(RESULTS / "selection_sunday_cutoff_coverage.csv",
              (dict(season=y, affected_entrant_team_seasons=len(affected[y]), **{k: by_season[y][k] for k in fields})
               for y in DEVELOPMENT))


if __name__ == "__main__":
    week6()
    selection_timing()
