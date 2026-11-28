"""Select and validate 60 stored scoring sequences, with deterministic failure reporting."""
import collections
import gzip
import hashlib
import heapq
import json
import re
from itertools import groupby

from common import RAW, RESULTS, digest, is_true, read_csv, write_csv, write_json
from archive_game_payloads import CACHE, PHASE5

SEED = "crystal-ball-kill-shot-pilot-v1"
QUOTAS = {
    # Format: (missing regulation, missing OT, array regulation, array OT)
    "2005": (4, 2, 0, 0),
    "2006–2009": (4, 2, 6, 2),
    "2010–2014": (5, 3, 8, 4),
    "2015–2019": (2, 2, 4, 2),
    "2021": (2, 1, 5, 2),
}


def era(season):
    if season == 2005 or season == 2021:
        return str(season)
    if season <= 2009:
        return "2006–2009"
    if season <= 2014:
        return "2010–2014"
    return "2015–2019"


def score_events(payload):
    events = payload["plays"]
    if not events:
        return ["no_scoring_array"], [], {}
    errors = set()
    normalized = []
    by_id, fingerprints, periods = set(), set(), set()
    previous_period, previous_clock = 0, 0
    points_by_side = [0, 0]
    home_id, away_id = payload["home_provider_id"], payload["away_provider_id"]
    if not home_id or not away_id or home_id == away_id:
        errors.add("game_participant_id_missing_or_ambiguous")
    for sequence, event in enumerate(events, 1):
        if not isinstance(event, dict):
            errors.add("malformed_event")
            continue
        try:
            period = int(event["period"])
            minute, sec = re.fullmatch(r"(\d{1,2}):(\d\d)", str(event["clock"])).groups()
            clock = int(minute) * 60 + int(sec)
            provider = str(event["teamId"])
            value = int(event["scoreValue"])
            printed = tuple(int(event[k]) for k in ("homeScore", "awayScore"))
        except (KeyError, ValueError, TypeError, AttributeError):
            errors.add("malformed_event")
            continue
        if int(sec) >= 60 or period < 1 or clock > (1200 if period <= 2 else 300):
            errors.add("period_or_clock_range")
        if period < previous_period or (period == previous_period and clock > previous_clock):
            errors.add("chronology")
        previous_period, previous_clock = period, clock
        periods.add(period)
        sig = (period, clock, provider, value, printed)
        event_id = str(event.get("id") or "")
        if sig in fingerprints or (event_id and event_id in by_id):
            errors.add("duplicate")
        fingerprints.add(sig)
        if event_id:
            by_id.add(event_id)
        if value not in {1, 2, 3}:
            errors.add("invalid_point_value")
        if not provider or provider not in {home_id, away_id}:
            errors.add("unknown_scoring_team")
            continue
        side = int(provider == away_id)
        points_by_side[side] += value
        if tuple(points_by_side) != printed:
            errors.add("running_score_mismatch")
        normalized.append(dict(sequence=sequence, source_event_id=event_id, period=period,
                               clock_seconds=clock, scoring_team_id=payload[("home_team_id", "away_team_id")[side]],
                               side=side, points=value, source_home_score=printed[0],
                               source_away_score=printed[1], replay_home_score=points_by_side[0],
                               replay_away_score=points_by_side[1]))
    expected_periods = int(payload["period_count"]) if payload["period_count"].isdigit() else 0
    if expected_periods < 2 or bool(expected_periods > 2) != payload["went_to_ot"]:
        errors.add("unverified_period_count")
    elif periods != set(range(1, expected_periods + 1)):
        errors.add("missing_or_extra_period")
    if tuple(points_by_side) != (int(payload["home_score"]), int(payload["away_score"])):
        errors.add("final_score_mismatch")
    stats = dict(replay_home=points_by_side[0], replay_away=points_by_side[1])
    if not errors:
        stats.update(run_stats(normalized))
    return sorted(errors), normalized, stats


def run_stats(events):
    """Halftime and overtime do not interrupt a run unless the opponent scores."""
    runs = [[], []]
    for side, sequence in groupby(events, key=lambda event: event["side"]):
        runs[side].append(sum(event["points"] for event in sequence))
    return dict(home_kill_shots=sum(r >= 10 for r in runs[0]), away_kill_shots=sum(r >= 10 for r in runs[1]),
                home_max_run=max(runs[0], default=0), away_max_run=max(runs[1], default=0))


def pilot():
    by_stratum = collections.defaultdict(list)
    # Retain the smallest hashes for each season/source group, then cycle groups to avoid
    # selecting all eligible candidates from one dense season or source.
    with gzip.open(CACHE, "rt") as source:
        for line in source:
            item = json.loads(line)
            if item["cutoff_day"]:
                continue
            stratum = era(item["season"])
            band = 2 * bool(item["plays"]) + int(item["went_to_ot"])
            quota = QUOTAS[stratum][band]
            if not quota:
                continue
            order = int(hashlib.sha256(f"{SEED}:{item['source']}:{item['source_game_id']}".encode()).hexdigest(), 16)
            heap = by_stratum[stratum, band, item["season"], item["source"]]
            heapq.heappush(heap, (-order, item["game_id"], item))
            if len(heap) > quota:
                heapq.heappop(heap)

    chosen = []
    for stratum, counts in QUOTAS.items():
        for band, quota in enumerate(counts):
            groups = [sorted(values, reverse=True) for key, values in sorted(by_stratum.items())
                      if key[:2] == (stratum, band)]
            spread = [items[i][2] for i in range(quota) for items in groups if len(items) > i]
            if len(spread) < quota:
                raise ValueError(f"Unfilled pilot stratum {(stratum, band)}: {len(spread)}/{quota}")
            chosen.extend((stratum, game) for game in spread[:quota])
    if len(chosen) != 60 or len({item["game_id"] for _, item in chosen}) != 60:
        raise ValueError("Pilot must have 60 unique games")
    chosen_ids = {item['game_id'] for _, item in chosen}
    periods = {row['game_id']: row['period_count'] for row in read_csv(PHASE5)
               if row['game_id'] in chosen_ids and is_true(row['is_home'])}
    game_rows, event_rows = [], []
    for stratum, item in sorted(chosen, key=lambda pair: (pair[1]["season"], pair[1]["date"], pair[1]["game_id"])):
        archive_period_count = item['period_count']
        item = dict(item, period_count=periods[item['game_id']])
        errors, events, stats = score_events(item)
        result = "valid" if not errors else "missing" if errors == ["no_scoring_array"] else "invalid"
        reason = "|".join(errors)
        repair = "" if result == "valid" else "authoritative_event_sequence_required"
        if result == "invalid" and "final_score_mismatch" not in errors:
            repair = "compare_independent_intermediate_scores_before_editing"
        fields = ["season", "game_id", "date", "source", "source_game_id", "name", "home_team_id", "away_team_id",
                  "period_count", "went_to_ot", "home_score", "away_score"]
        game_rows.append(dict({k: item[k] for k in fields}, era=stratum, archive_period_count=archive_period_count if archive_period_count.isdigit() else "",
                              period_count_source="matched Phase 5 game export", result=result, failure_reasons=reason,
                              repair_status=repair, event_count=len(item["plays"] or []),
                              **{k: stats.get(k) for k in ("replay_home", "replay_away", "home_kill_shots",
                                                         "away_kill_shots", "home_max_run", "away_max_run")}))
        for event in events:
            event_rows.append(dict(season=item["season"], game_id=item["game_id"], source=item["source"],
                                   source_game_id=item["source_game_id"], result=result, **event))

    write_csv(RAW / "scoring/pilot_events.csv", event_rows)
    write_csv(RESULTS / "kill_shot_pilot_games.csv", game_rows)
    grouped = collections.Counter((r["season"], r["source"], r["result"], reason)
                                  for r in game_rows for reason in (r["failure_reasons"].split("|") or [""]))
    write_csv(RESULTS / "kill_shot_pilot_breakdown.csv",
              (dict(season=y, source=s, result=r, failure_reason=f, games=n)
               for (y, s, r, f), n in sorted(grouped.items())))
    write_json(RESULTS / "kill_shot_pilot_manifest.json",
               dict(seed=SEED, strata=QUOTAS, games=len(game_rows),
                    result_counts=dict(collections.Counter(row["result"] for row in game_rows)),
                    archive_cache_sha256=digest(CACHE), phase5_game_export_sha256=digest(PHASE5), scoring_fetches=0))
    print(dict(collections.Counter(row["result"] for row in game_rows)))


if __name__ == "__main__":
    pilot()
