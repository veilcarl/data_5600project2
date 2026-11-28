"""Build a conservative and isolated date/UTC availability mask for D1 games."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from paths import DEVELOPMENT, GAMES, OLD, RAW, REFERENCE, RESULTS, digest, is_true, paragraphs, read_csv, write_csv, write_json
from common import read_reference
from replay import identity
from scoring_payloads import DEST, payloads

EAST = "America/New_York"
CENTRAL = "America/Chicago"
PACIFIC = "America/Los_Angeles"
ZONES = {
    **dict.fromkeys("CT DE DC GA MA MD NC NH NJ NY OH PA RI SC VA VT WV".split(), EAST),
    **dict.fromkeys("AL AR IA IL LA MN MO MS OK WI".split(), CENTRAL),
    **dict.fromkeys("CA WA".split(), PACIFIC),
    **dict.fromkeys("CO NM UT WY".split(), "America/Denver"),
    "AZ":"America/Phoenix", "IN":"America/Indiana/Indianapolis", "HI":"Pacific/Honolulu",
}
CITY_ZONES = {"Nashville":CENTRAL, "Memphis":CENTRAL, "Chattanooga":EAST, "Knoxville":EAST, "Louisville":EAST,
              "Dallas":CENTRAL, "Houston":CENTRAL,"Fort Worth":CENTRAL,"Frisco":CENTRAL,"Katy":CENTRAL,
              "El Paso":"America/Denver","Austin":CENTRAL,"San Antonio":CENTRAL,
              "Las Vegas":PACIFIC,"Reno":PACIFIC,"Henderson":PACIFIC,"Portland":PACIFIC,
              "Omaha":CENTRAL,"Sioux Falls":CENTRAL,"Kansas City":CENTRAL,"Wichita":CENTRAL,
              "Orlando":EAST,"Tampa":EAST,"Gainesville":EAST,"Jacksonville":EAST,"Miami":EAST}


def parse(value):
    if not value:
        return None
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError(f"Timestamp missing offset: {value}")
    return stamp.astimezone(timezone.utc)


def adjudicate(day, cutoff_date, cutoff, scheduled, final_bound, game_book_boundary=False):
    if day < cutoff_date:
        return "include", "stored_date_before_selection_day"
    if day > cutoff_date:
        return "exclude", "date_after_selection_day"
    if final_bound and scheduled and final_bound < scheduled:
        return "unresolved", "contradictory_start_and_final_evidence"
    if final_bound and cutoff and final_bound < cutoff:
        return "include", "official_final_available_before_cutoff"
    if scheduled and cutoff and scheduled >= cutoff:
        # A published scheduled start alone does not establish actual tip or final.
        return "unresolved", "scheduled_tip_at_or_after_cutoff_final_unverified"
    if game_book_boundary:
        return "unresolved", "game_book_finish_at_cutoff_insufficient_precision"
    if not cutoff:
        return "unresolved", "announcement_time_unavailable"
    return "unresolved", "final_availability_unverified"


def main():
    reviewed = paragraphs(REFERENCE / "cutoff_evidence.json")
    times = read_reference("forecast_cutoffs.json") | read_reference("broadcast_timing_evidence.json") | reviewed["broadcast"]
    exceptions = paragraphs(REFERENCE / "noncompetitive_finals.json")
    exceptions_found = []
    old = {r["game_id"]: r for r in read_csv(OLD/"macfax/live_game_metadata.csv")}
    legacy = {r["game_id"]: r for r in read_csv(OLD/"processed/selection_sunday_start_comparison.csv")}
    wanted = {identity(dict(old[k], date=old[k]["game_date"])): k for k in legacy}
    archive_by_key = defaultdict(list)
    for y in DEVELOPMENT:
        for row in payloads(DEST / f"archive/{y}.jsonl.gz"):
            key = identity(row)
            if key in wanted:
                archive_by_key[key].append(row)
    games, uncertain = [], []
    collected = set()
    coverage = defaultdict(Counter)
    for row in read_csv(GAMES):
        if not is_true(row["is_home"]):
            continue
        game_id, y = row["game_id"], row["season"]
        source = times[y]
        forecast = parse(source["scheduled_utc"])
        if forecast.date().isoformat() != row["selection_sunday_date"]:
            raise ValueError(f"Broadcast date differs from stored selection date for {y}")
        day, tip, local_date, local_time, venue_reason, city, state, tz = row["game_date"], "", "", "", "", "", "", ""
        final_bound, final_source, final_evidence = "", "", ""
        data = old[game_id]
        if game_id in legacy:
            tip = legacy[game_id]["legacy_start_utc"]
            key = identity(dict(data, date=data["game_date"]))
            candidates = archive_by_key.get(key, [])
            if len(candidates) == 1:
                venue = (candidates[0]["venue"] or {}).get("address") or {}
                city, state = venue.get("city", ""), venue.get("state", "")
                venue_reason = "archive exact composite identity"
            evidence = reviewed["finals"].get(data["source_game_id"]) if data["source"] == "espn" else None
            if evidence:
                if [str(evidence[f"{side}_score"]) for side in ("home","away")] != [data["home_score"],data["away_score"]]:
                    raise ValueError(f"Final evidence score identity differs for {game_id}")
                city, state = evidence["city"], evidence["state"]
                tz = evidence["timezone"]
                venue_reason = "venue confirmed with official game evidence"
                final_source, final_bound, final_evidence = (evidence[k] for k in ("source","final_known_by_utc","evidence_type"))
                collected.add(data["source_game_id"])
            tz = tz or CITY_ZONES.get(city, ZONES.get(state, ""))
            if tz and tip:
                stamp = parse(tip).astimezone(ZoneInfo(tz))
                local_date, local_time = stamp.date().isoformat(), stamp.isoformat()
        decision, reason = adjudicate(day,row["selection_sunday_date"],forecast,parse(tip),parse(final_bound),
                                      "nominal finish" in final_evidence)
        exceptional_source = ""
        if data["source"] == "espn" and data["source_game_id"] in exceptions:
            ey, eh, ea, reason, exceptional_source = exceptions[data["source_game_id"]]
            assert (str(ey),str(eh),str(ea))==(y,data["home_score"],data["away_score"])
            decision = "exclude"
            exceptions_found.append(dict(season=y,game_id=game_id,provider_game_id=data["source_game_id"],
                                         reason=reason,source=exceptional_source))
        item = dict(season=y, game_id=game_id, home_team_id=row["team_id"],away_team_id=row["opp_id"],
                    provider=data["source"],provider_game_id=data["source_game_id"],stored_date=day,
                    selection_date=row["selection_sunday_date"],forecast_conservative_utc=source["scheduled_utc"],
                    decision=decision, strict_include=decision=="include", reason=reason, exception_source=exceptional_source)
        games.append(item)
        coverage[y][decision] += 1
        if game_id in legacy:
            coverage[y]["same_day"] += 1
            coverage[y]["same_day_included"] += decision == "include"
            coverage[y]["same_day_timezone_known"] += bool(tz)
            coverage[y]["same_day_local_prior_date"] += bool(local_date and local_date < day)
            uncertain.append(dict(**item, announcement_source=source["source"],scheduled_start_utc=tip,
                                  venue_city=city,venue_state=state,venue_timezone=tz,venue_evidence=venue_reason,
                                  scheduled_tip_venue_local=local_time,venue_local_tip_date=local_date,
                                  upper_bound_final_known_by_utc=final_bound,final_source=final_source,
                                  final_evidence_type=final_evidence))
    assert len(games)==len({r["game_id"] for r in games})==81926
    assert len(uncertain)==181 and collected==set(reviewed["finals"])
    write_csv(RAW/"cutoff/eligibility.csv",games)
    write_csv(RAW/"cutoff/same_day_evidence.csv",uncertain)
    assert len(exceptions_found)==len(exceptions)
    write_csv(RESULTS/"confirmed_noncompetitive_finals.csv",exceptions_found)
    fields = ("include","exclude","unresolved","same_day","same_day_included","same_day_timezone_known",
              "same_day_local_prior_date")
    write_csv(RESULTS/"cutoff_season_coverage.csv",[dict(season=y,**{k:coverage[str(y)][k] for k in fields})
              for y in DEVELOPMENT])
    write_json(RESULTS/"cutoff_manifest.json", dict(eligibility_sha256=digest(RAW/"cutoff/eligibility.csv"),
               ambiguity_sha256=digest(RAW/"cutoff/same_day_evidence.csv"),
               timestamp_rule="Conservative scheduled broadcast start. A scheduled tip never proves game final availability.",
               known_before="Official published final bounds strictly earlier than the broadcast; stored pre-date finals in scope."))


if __name__ == "__main__":
    main()
