"""Resolve two open records within the already reviewed conference and coach pilots."""
from paths import OLD, RAW, REFERENCE, RESULTS, paragraphs, read_csv, write_csv
from replay import provider_teams
from scoring_payloads import DEST, payloads
from common import TeamIndex


def main():
    urls=paragraphs(REFERENCE/"pilot_followup_sources.json")
    index=TeamIndex()
    item="401300965"
    snapshots=[next(row for row in payloads(DEST/f"{snap}/2021.jsonl.gz")
                    if row["source_game_id"]==item and row["source"]=="espn")
               for snap in ("live","archive")]
    live,archive=snapshots
    assert live["date"]==archive["date"]=="2021-03-09"
    assert [int(live[f"{s}_score"]) for s in ("home","away")] == [
        int(archive[f"{s}_score"]) for s in ("home","away")] == [86,51]
    assert [provider_teams(s) for s in snapshots]==[(["150","103"],False)]*2
    assert str(live["home_team_id"])==index.resolve(2021,"Duke")
    assert str(live["away_team_id"])==index.resolve(2021,"Boston College")
    assert str(archive["away_team_id"])==index.resolve(2021,"Boston University")
    coach_file=OLD/"processed/coach_selection_features.csv"
    coaches=list(read_csv(coach_file))
    target=[r for r in coaches if r["season"]=="2008" and r["coach_id"]=="dandakich"]
    assert len(target)==1 and target[0]["prior_d1_head_coach_seasons"]=="10"
    target[0].update(prior_ncaa_appearances=0,prior_wins=0,prior_final_fours=0,prior_titles=0,
        assistant_history="Indiana graduate assistant 1985–87 and full-time assistant 1987–97",
        career_source=urls["B"],provenance="Prior NCAA head-coaching record closed using Bowling Green school history and Indiana contemporaneous game notes.")
    write_csv(RAW/"pilots/coach_selection_features.csv",coaches)
    write_csv(RAW/"pilots/conference_followup.csv",[dict(season=2021,conference="ACC",provider="espn",
        provider_game_id=item,live_game_id=live["game_id"],archive_game_id=archive["game_id"],
        live_away_team_id=live["away_team_id"],archive_away_team_id=archive["away_team_id"],
        official_away_team="Boston College",provider_away_team_id=103,round="first",home_score=86,
        away_score=51,classification="verified_by_ACC_and_matching_provider_participants",source=urls["A"])])
    write_csv(RESULTS/"conference_coach_pilot_followup.csv",[
        dict(package="conference",case="2021 Boston College at Duke",status="resolved_for_pilot",
             source=urls["A"],note="Archive team ID differs from live. Official ACC score, team identities and provider IDs agree."),
        dict(package="coaching",case="2008 Dan Dakich",status="verified_prior_NCAA_head_coaching_zero",
             source=urls["B"],note="Ten prior Bowling Green seasons and interim appointment checked with Indiana.")])
    # The broader scoring replay deliberately retains the previously flagged numeric conflict.


if __name__=="__main__":
    main()
