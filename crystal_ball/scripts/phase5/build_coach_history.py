"""Build a small coaching pilot using primary dated records and prior-only counts."""
from collections import Counter

from common import RAW, RESULTS, DEVELOPMENT, TeamIndex, is_true, normalized, read_evidence, write_csv, write_json


def main():
    evidence = read_evidence("coaching_evidence.json")
    index = TeamIndex()
    rows = []
    identity = set()
    for item in evidence:
        season, school = item["season"], item["team"]
        team_id = index.resolve(season, school)
        if (season, team_id) in identity:
            raise ValueError("Multiple coach assignments in the pilot")
        identity.add((season, team_id))
        if not any(row["team_id"] == team_id and is_true(row["made_tournament"]) for row in index.by_year[season]):
            raise ValueError(f"Pilot coach is not a development entrant: {season} {school}")
        career = item["prior_d1_head_coach_seasons"]
        tenure = item["current_program_season"]
        played_before = item["prior_ncaa_years"]
        if tenure < 1 or career < tenure - 1 or (played_before is not None and
                (len(played_before) != len(set(played_before)) or any(y >= season for y in played_before))):
            raise ValueError(f"Invalid prior history: {season} {school}")
        rows.append(dict(season=season, team_id=team_id, team=school, coach_id=normalized(item["coach"]),
                         head_coach=item["coach"], interim=item["interim"], first_year_at_program=tenure == 1,
                         program_tenure_season=tenure, prior_d1_head_coach_seasons=career,
                         prior_ncaa_appearances=None if played_before is None else len(played_before),
                         prior_ncaa_years="" if played_before is None else "|".join(map(str, played_before)),
                         prior_wins=item.get("prior_wins"), prior_final_fours=item.get("prior_final_fours"),
                         prior_titles=item.get("prior_titles"), assistant_history=item.get("assistant_history"),
                         announcement_or_effective_date=item.get("effective_date"), source=item["source"],
                         career_source=item["career_source"], provenance=item["notes"]))
    write_csv(RAW / "processed/coach_selection_features.csv", rows)
    n = Counter(r["season"] for r in rows)
    write_csv(RESULTS / "coach_pilot_coverage.csv",
              (dict(season=year, verified_assignment_rows=n[year],
                    prior_tourney_coverage=sum(r["season"] == year and r["prior_ncaa_appearances"] is not None for r in rows),
                    interim_cases=sum(r["season"] == year and r["interim"] for r in rows)) for year in DEVELOPMENT))
    write_csv(RESULTS / "coach_identity_matching.csv", (dict(season=r["season"], team_id=r["team_id"],
              coach_id=r["coach_id"], coach=r["head_coach"], match_method="dated school or league record",
              source=r["source"]) for r in rows))
    write_json(RESULTS / "coach_pilot_manifest.json", dict(rows=len(rows), scope="purposive pilot; assignment identity verified; no inference to all entrants"))


if __name__ == "__main__":
    main()
