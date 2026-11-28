"""Compare an explicit metadata classifier with independent conference records."""
import collections
import re
from datetime import date

from archive_game_payloads import CONFERENCE
from common import RAW, RESULTS, TeamIndex, read_csv, read_evidence, write_csv, write_json


def classify(row, note_pattern, event_id):
    headline = row["headline"]
    candidate = bool(re.search(note_pattern, headline, re.I) or (event_id and row["tournament_id"] == event_id))
    if not candidate:
        return dict(tournament=False, round="", status="non_tournament_marker")
    rounds = {"first": r"\b1st round\b", "second": r"\b2nd round\b",
              "quarterfinal": r"\bquarterfinals?\b", "semifinal": r"\bsemifinals?\b",
              "final": r"\bfinal\b|^big ten championship$"}
    stage = next((key for key, pattern in rounds.items() if re.search(pattern, headline, re.I)), "")
    if re.search(r"uncontested|cancel[el]*", headline, re.I):
        status = "advance_without_play"
    elif re.search(r"forfeit", headline, re.I):
        status = "forfeit_review"
    elif row["status"] == "final":
        status = "played"
    else:
        status = "unresolved"
    return dict(tournament=True, round=stage, status=status)


def main():
    teams = TeamIndex()
    archive = {(int(row["season"]), row["source_game_id"]): row for row in read_csv(CONFERENCE)}
    editions = read_evidence("conference_evidence.json")
    games, ids, team_rows, summaries = [], [], [], []
    for item in editions:
        year, conf = item["season"], item["conference"]
        if item.get("no_tournament"):
            aq_name = item.get("automatic_bid_team", "")
            if aq_name:
                team_rows.append(dict(season=year, conference=conf, team_id=teams.resolve(year, aq_name),
                                      team=aq_name, first_assigned_round="", first_assigned_local_date="",
                                      first_played_round="", first_played_local_date="", opening_byes="",
                                      advancement_without_play="", won_tournament="", automatic_bid=True,
                                      bid_source=item["bid_source"]))
            summaries.append(dict(season=year, conference=conf, official_tournament_games=0, controls=0, joined=0,
                                  classification_agreement=0, round_verified_by_metadata=0, round_unresolved_in_metadata=0,
                                  contested_score_agreement=0, advancement_only_games=0, official_champion="",
                                  automatic_bid_team=aq_name, status=item["status"]))
            continue
        per_team = collections.defaultdict(list)
        counts = collections.Counter()
        for case in item["events"]:
            # Source game ID locates a candidate independently reconciled against the official teams/date/score.
            key, local_date, stage, t1, score_1, t2, score_2, status = case
            expected = stage != "regular"
            state = archive.get((year, key))
            id1, id2 = teams.resolve(year, t1), teams.resolve(year, t2)
            real_teams = {id1, id2}
            matched = bool(state and {state["home_team_id"], state["away_team_id"]} == real_teams and
                           abs((date.fromisoformat(local_date) - date.fromisoformat(state["date"])).days) <= 1)
            guess = classify(state, item["note_pattern"], item["provider_tournament_id"]) if matched else {
                "tournament": None, "round": "", "status": "unmatched"}
            score_agrees = ""
            if matched and status == "played":
                official_score = {id1: score_1, id2: score_2}
                score_agrees = (int(state["home_score"]) == official_score[state["home_team_id"]]
                                and int(state["away_score"]) == official_score[state["away_team_id"]])
            counts["positive"] += expected
            counts["controls"] += not expected
            counts["matched"] += matched
            counts["agree"] += matched and guess["tournament"] == expected
            counts["round_agree"] += expected and guess["round"] == stage
            counts["round_missing"] += expected and not guess["round"]
            counts["score_agree"] += expected and score_agrees is True
            counts["advance_only"] += status == "advance_without_play"
            winner = (id1 if score_1 > score_2 else id2) if status == "played" else id1
            games.append(dict(season=year, conference=conf, source_game_id=key,
                              archive_game_id=state["game_id"] if matched else "", official_local_date=local_date,
                              archive_date=state["date"] if matched else "", official_round=stage,
                              team_1_id=id1, team_2_id=id2, team_1_score=score_1, team_2_score=score_2,
                              advancement_team_id=winner if expected else "", official_status=status,
                              matched_identity=matched, metadata_round=guess["round"], metadata_status=guess["status"],
                              metadata_tournament=guess["tournament"], score_agrees=score_agrees,
                              tournament_id=f"{year}:{conf}" if expected else "",
                              provider_tournament_id=state["tournament_id"] if matched else "",
                              evidence_url=item.get("exceptions", {}).get(key, item["source"])))
            if expected:
                for team, team_id in [(t1, id1), (t2, id2)]:
                    info = (local_date, item["rounds_in_order"].index(stage), stage, status, team, winner == team_id)
                    per_team[team_id].append(info)
            ids.append(dict(season=year, league=conf, local_date=local_date, source_game_id=key,
                            game_id=state["game_id"] if matched else "", match_status="verified" if matched else "unresolved",
                            match_basis="provider event ID, both teams and local/UTC date corroboration"))
        champ = teams.resolve(year, item["champion"])
        if sum(any(game[2] == "final" and game[5] for game in rows)
               for rows in per_team.values()) != 1 or not any(g[2] == "final" and g[5] for g in per_team[champ]):
            raise ValueError(f"Unverified conference champion {year} {conf}")
        for team_id, cases in per_team.items():
            cases.sort()
            first = cases[0]
            played = next((c for c in cases if c[3] == "played"), None)
            team_rows.append(dict(season=year, conference=conf, team_id=team_id, team=first[4],
                                  first_assigned_round=first[2], first_assigned_local_date=first[0],
                                  first_played_round=played[2] if played else "",
                                  first_played_local_date=played[0] if played else "",
                                  opening_byes=first[1], advancement_without_play=sum(c[3] != "played" and c[5] for c in cases),
                                  won_tournament=team_id == champ,
                                  automatic_bid=team_id == champ if item.get("aq_verified") else "",
                                  bid_source=item["bid_source"]))
        summaries.append(dict(season=year, conference=conf, official_tournament_games=counts["positive"],
                              controls=counts["controls"], joined=counts["matched"], classification_agreement=counts["agree"],
                              round_verified_by_metadata=counts["round_agree"],
                              round_unresolved_in_metadata=counts["round_missing"], contested_score_agreement=counts["score_agree"],
                              advancement_only_games=counts["advance_only"], official_champion=item["champion"],
                              automatic_bid_team=item["champion"] if item.get("aq_verified") else "",
                              status="pilot_complete"))
    write_csv(RAW / "processed/conference_games.csv", games)
    write_csv(RAW / "processed/conference_team_status.csv", team_rows)
    write_csv(RESULTS / "conference_pilot_coverage.csv", summaries)
    write_csv(RESULTS / "conference_identity_matching.csv", ids)
    write_json(RESULTS / "conference_pilot_manifest.json",
               dict(scope=[dict(season=i["season"], conference=i["conference"], source=i["source"]) for i in editions],
                    classifier="Explicit archived tournament ID or named tournament note",
                    ambiguity="Date only locates and corroborates candidate identities; unproven advances are not played wins."))


if __name__ == "__main__":
    main()
