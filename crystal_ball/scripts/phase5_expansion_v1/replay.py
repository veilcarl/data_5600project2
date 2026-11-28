"""Replay local scoring candidates and quarantine unresolved snapshot identities."""
import argparse
from collections import Counter, defaultdict
from itertools import groupby

from paths import DEVELOPMENT, GAMES, OLD, RAW, budget, digest, is_true, read_csv, write_csv, write_json, year_options
from scoring_payloads import DEST, checksum, payloads
from validate_scoring_sequences import run_stats, score_events


def identity(row):
    return tuple(str(row[key]) if row.get(key) is not None else "" for key in ("season", "source", "source_game_id", "date",
                 "home_team_id", "away_team_id", "home_score", "away_score"))


def valid_cross_key(row):
    return all(identity(row)) and row["source_game_id"] != r"\N"


def canonical(box, old):
    return dict(season=box["season"], date=box["game_date"], home_team_id=box["team_id"],
                away_team_id=box["opp_id"], home_score=box["pts"], away_score=box["opp_pts"],
                source=old["source"], source_game_id=old["source_game_id"])


def provider_teams(row):
    by_side = {p.get("homeAway"): str((p.get("team") or {}).get("id") or "")
               for p in row.get("scoreboard") or []}
    fallback = [str(row.get(f"{side}_provider") or "") for side in ("home", "away")]
    values = [by_side.get(side) or value for side, value in zip(("home", "away"), fallback, strict=True)]
    conflicting = any(b and a and b != a for a, b in zip(values, fallback, strict=True))
    return values, conflicting


def replay(row, box):
    if not row:
        return "unavailable", [], {}, ()
    plays = row.get("plays")
    if plays is None or plays == []:
        return "missing", ["no_scoring_array"], {}, ()
    if not isinstance(plays, list):
        return "invalid", ["scoring_array_not_list"], {}, ()
    (home, away), conflict = provider_teams(row)
    if conflict:
        return "invalid", ["conflicting_provider_participants"], {}, ()
    period = str(box["period_count"] or "")
    observed = str(row.get("period_count") or "")
    if period.isdigit() and observed.isdigit() and period != observed:
        return "invalid", ["snapshot_period_count_conflict"], {}, ()
    errors, events, stats = score_events(dict(plays=plays, home_provider_id=home, away_provider_id=away,
        period_count=period if period.isdigit() else observed, went_to_ot=is_true(box["went_to_ot"]),
        home_team_id=str(row["home_team_id"]), away_team_id=str(row["away_team_id"]),
        home_score=row["home_score"], away_score=row["away_score"]))
    if errors:
        return "invalid", errors, {}, ()
    signature = tuple((e["period"], e["clock_seconds"], e["side"], e["points"]) for e in events)
    sensitivity = Counter()
    for period_no, events_in_period in groupby(events, key=lambda event: event["period"]):
        part = run_stats(events_in_period)
        sensitivity.update({k: part[k] for k in ("home_kill_shots", "away_kill_shots")})
    stats.update(home_period_reset=sensitivity["home_kill_shots"], away_period_reset=sensitivity["away_kill_shots"])
    return "valid", [], stats, signature


def choose(live_replay, archive_replay):
    left, right = live_replay[0], archive_replay[0]
    if left == right == "valid":
        if live_replay[3] != archive_replay[3]:
            return "quarantined", "valid_sequence_disagreement", "", {}
        return "valid", "", "both_agree", live_replay[2]
    if left == "valid":
        return "valid", "", "live", live_replay[2]
    if right == "valid":
        return "valid", "", "archive", archive_replay[2]
    if "invalid" in (left, right):
        return "invalid", "|".join(sorted(set(live_replay[1] + archive_replay[1]))), "", {}
    return "missing", "no_matched_scoring_array", "", {}


def replay_year(year, boxes, old):
    caches = [DEST / f"{source}/{year}.jsonl.gz" for source in ("live", "archive")]
    paths = [RAW / f"scoring/replay/{year}.csv", RAW / f"scoring/replay/{year}.conflicts.csv"]
    meta = RAW / f"scoring/replay/{year}.json"
    if not all(checksum(p) for p in caches):
        raise FileNotFoundError(f"Extract scoring first for {year}")
    inputs = {p.parent.name: digest(p) for p in caches}
    if meta.exists():
        from paths import paragraphs
        m = paragraphs(meta)
        if m["inputs"] != inputs or m["sha256"] != [digest(p) for p in paths]:
            raise ValueError(f"Cached replay differs in {year}")
        return
    keyed = [defaultdict(list), defaultdict(list)]
    archive_ids = {}
    for n, path in enumerate(caches):
        for rec in payloads(path):
            if valid_cross_key(rec):
                keyed[n][identity(rec)].append(rec)
            if n == 1:
                archive_ids[str(rec["game_id"])] = identity(rec)
    saved, conflicts = [], []
    for row in boxes:
        game_id = row["game_id"]
        key = identity(canonical(row, old[game_id]))
        if key != identity(dict(old[game_id], date=old[game_id]["game_date"])):
            raise ValueError(f"Legacy game identity differs from metadata for {game_id}")
        match = [source.get(key, []) for source in keyed]
        available = [rows[0] if len(rows) == 1 else None for rows in match]
        results = [replay(rec, row) for rec in available]
        status, reason, picked, stats = choose(*results)
        numeric_conflict = game_id in archive_ids and archive_ids[game_id][0:1]+archive_ids[game_id][3:] != key[0:1]+key[3:]
        conflict_class = ""
        if numeric_conflict:
            conflict_class = ("resolved_by_full_provider_identity" if available[1] is not None
                              else "archive_numeric_id_quarantined")
        if numeric_conflict or max(map(len, match)) > 1 or status == "quarantined":
            conflicts.append(dict(season=year, game_id=game_id, source=key[1], source_game_id=key[2],
                                numeric_conflict=numeric_conflict, resolution=conflict_class,
                                archive_numeric_identity="|".join(archive_ids.get(game_id, ())),
                                verified_archive_game_id=available[1]["game_id"] if available[1] else "",
                                live_duplicate_key=len(match[0]) > 1, archive_duplicate_key=len(match[1]) > 1,
                                valid_sequence_disagreement=status == "quarantined"))
        saved.append(dict(season=year, game_id=game_id, date=row["game_date"], provider=key[1], provider_game_id=key[2],
                          home_team_id=row["team_id"], away_team_id=row["opp_id"],
                          venue="neutral" if is_true(row["neutral_site"]) else "home_away",
                          preselection_date=row["selection_sunday_date"], period_count=row["period_count"],
                          possessions=row["possessions"], numeric_conflict=numeric_conflict, resolution=conflict_class,
                          live_identity_status="unique" if len(match[0])==1 else "duplicate" if match[0] else "no_full_match",
                          archive_identity_status="unique" if len(match[1])==1 else "duplicate" if match[1] else "no_full_match",
                          archive_game_id=available[1]["game_id"] if available[1] else "",
                          live_status=results[0][0], archive_status=results[1][0],
                          live_failure="|".join(results[0][1]), archive_failure="|".join(results[1][1]),
                          replay_status=status, failure=reason, selected_source=picked,
                          **{field: stats.get(field) for field in ("home_kill_shots", "away_kill_shots", "home_max_run",
                              "away_max_run", "home_period_reset", "away_period_reset")}))
    write_csv(paths[0], saved)
    write_csv(paths[1], conflicts, ["season","game_id","source","source_game_id","numeric_conflict","resolution",
              "archive_numeric_identity","verified_archive_game_id","live_duplicate_key","archive_duplicate_key",
              "valid_sequence_disagreement"])
    budget()
    write_json(meta, dict(season=year, inputs=inputs, games=len(saved), sha256=[digest(p) for p in paths],
                         statuses=Counter(r["replay_status"] for r in saved), conflicts=len(conflicts)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", nargs="+", type=int, choices=DEVELOPMENT)
    args = parser.parse_args()
    years = year_options(args.seasons)
    by_year = defaultdict(list)
    for row in read_csv(GAMES):
        if int(row["season"]) in years and is_true(row["is_home"]):
            by_year[int(row["season"])].append(row)
    old = {r["game_id"]: r for r in read_csv(OLD / "macfax/live_game_metadata.csv")}
    prior = list(read_csv(OLD / "macfax/live_archive_conflicts.csv"))
    for y in years:
        replay_year(y, by_year[y], old)
    # Previous mismatch IDs must be explicitly dispositioned, even if a changed date/status
    # moved their old records outside the new extraction window.
    if years == DEVELOPMENT:
        conflicts = {(r["season"], r["game_id"]): r for year in years
                     for r in read_csv(RAW / f"scoring/replay/{year}.conflicts.csv")}
        found = []
        for item in prior:
            row = conflicts.get((item["season"], item["live_game_id"]), {})
            found.append(dict(**item, expansion_resolution=row.get("resolution") or
                              "archive_numeric_id_quarantined_no_old_candidate",
                              verified_archive_game_id=row.get("verified_archive_game_id", "")))
        write_csv(RAW / "scoring/prior_numeric_conflicts.csv", found)


if __name__ == "__main__":
    main()
