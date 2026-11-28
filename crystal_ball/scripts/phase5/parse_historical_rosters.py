"""Test season-specific height records against same-season box evidence only."""
import collections
import csv
import gzip
from datetime import date

from common import RAW, RESULTS, TeamIndex, normalized, read_evidence, write_csv, write_json
from export_player_boxes import DEST


def match_player(rows, name, anchor, points, minutes):
    ids = {row["player_id"] for row in rows if normalized(row["display_name"]) == normalized(name)}
    if len(ids) != 1:
        return "", "missing_player" if not ids else "ambiguous_player"
    candidate = next(iter(ids))
    if points is None or not anchor:
        return candidate, "same_season_team_candidate_only"
    witness = [p for p in anchor if p["player_id"] == candidate and int(p["points"]) == points
               and (minutes is None or abs(float(p["minutes"]) - minutes) <= 1)]
    return candidate, "same_season_box_corroborated" if len(witness) == 1 else "box_line_disagrees"


def main():
    index = TeamIndex()
    records, coverage = [], []
    for group in read_evidence("height_evidence.json"):
        year = group["season"]
        team_id = index.resolve(year, group["team"])
        opponent = index.resolve(year, group["game_opponent"])
        spot_date = date.fromisoformat(group["game_local_date"])
        with gzip.open(DEST / f"{year}.csv.gz", "rt", newline="") as file:
            rows = [r for r in csv.DictReader(file) if r["team_id"] == team_id and r["cutoff_status"] == "before_cutoff_date"]
        anchor = [r for r in rows if r["opponent_id"] == opponent
                  and abs((date.fromisoformat(r["game_date"]) - spot_date).days) <= 1]
        if len({r["game_id"] for r in anchor}) > 1:
            raise ValueError("Height anchor resolves to more than one historical game")
        minutes_by_id = collections.Counter()
        for r in rows:
            minutes_by_id[r["player_id"]] += float(r["minutes"])
        categories = collections.Counter()
        covered_ids = set()
        for name, comparison_name, pos, inches, jersey, points, game_minutes in group["players"]:
            if not (60 <= inches <= 95 and pos in {"G", "F", "C", "G/F", "F/C"}):
                raise ValueError("Invalid measurement")
            player_id, matching = match_player(rows, comparison_name or name, anchor, points, game_minutes)
            categories[matching] += 1
            if matching == "same_season_box_corroborated":
                if player_id in covered_ids:
                    raise ValueError("Multiple source players mapped to one MacFax player")
                covered_ids.add(player_id)
            records.append(dict(season=year, team_id=team_id, team=group["team"], listed_name=name,
                                position=pos, height_inches=inches, listed_jersey=jersey,
                                player_id=player_id if matching == "same_season_box_corroborated" else "",
                                provisional_player_id=player_id if matching != "same_season_box_corroborated" else "",
                                status=matching, roster_source=group["roster"],
                                verification_source=group["box_source"], anchor_local_date=group["game_local_date"],
                                height_as_of_status=group["age_of_measurement"]))
        total = sum(minutes_by_id.values())
        covered = sum(minutes_by_id[k] for k in covered_ids)
        coverage.append(dict(season=year, team=group["team"], sampled_measurements=len(group["players"]),
                             corroborated=categories["same_season_box_corroborated"],
                             provisional=categories["same_season_team_candidate_only"],
                             point_or_minute_conflicts=categories["box_line_disagrees"],
                             missing_or_ambiguous=categories["missing_player"] + categories["ambiguous_player"],
                             corroborated_minute_pct=round(100 * covered / total, 2) if total else None,
                             timeline=group["age_of_measurement"]))
    write_csv(RAW / "processed/player_season_measurements.csv", records)
    write_csv(RESULTS / "height_pilot_coverage.csv", coverage)
    write_csv(RESULTS / "height_identity_matching.csv",
              (dict(season=r["season"], team_id=r["team_id"], listed_name=r["listed_name"],
                    match_status=r["status"], roster_source=r["roster_source"], box_source=r["verification_source"])
               for r in records))
    write_json(RESULTS / "height_pilot_manifest.json", dict(sampled=len(records), team_seasons=len(coverage),
               identity="same team/season, unique local candidate, and independent public same-game points or minutes + points",
               scope="Pilot selection is purposive. Neither coverage nor agreement estimates population accuracy."))


if __name__ == "__main__":
    main()
