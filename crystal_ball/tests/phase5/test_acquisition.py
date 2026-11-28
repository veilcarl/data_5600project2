"""Contract tests for Phase 5 independent acquisition and validation utilities."""
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/phase5"))

from audit_week6_and_cutoffs import counts_before_forecast
from build_conference_tournaments import classify
from build_player_features import STATS, check_stats
from parse_announced_brackets import build
from parse_historical_rosters import match_player
from parse_preseason_ap import completeness
from validate_scoring_sequences import score_events


def play(period, clock, team, points, home, away):
    return dict(period=period, clock=clock, teamId=team, scoreValue=points,
                homeScore=home, awayScore=away)


def fixture():
    events = [play(1, "1:00", "h", 3, 3, 0), play(1, "0:15", "h", 2, 5, 0),
              play(2, "19:45", "h", 3, 8, 0), play(2, "19:45", "h", 1, 9, 0),
              play(2, "19:45", "h", 1, 10, 0), play(2, "18:00", "h", 2, 12, 0),
              play(2, "5:00", "a", 3, 12, 3), play(2, "4:50", "a", 3, 12, 6),
              play(2, "4:00", "a", 3, 12, 9), play(2, "0:20", "a", 3, 12, 12),
              play(3, "0:03", "h", 2, 14, 12)]
    return dict(plays=events, home_provider_id="h", away_provider_id="a", home_team_id="11", away_team_id="22",
                home_score="14", away_score="12", period_count="3", went_to_ot=True)


class ScoringTests(unittest.TestCase):
    def test_halftime_continues_run_equal_clocks_distinct_and_overtime(self):
        errors, _, stats = score_events(fixture())
        self.assertEqual(errors, [])
        self.assertEqual((stats["home_kill_shots"], stats["away_kill_shots"], stats["home_max_run"]), (1, 1, 12))

    def test_final_only_not_enough(self):
        item = fixture()
        item["plays"][3]["homeScore"] = 10
        errors, _, stats = score_events(item)
        self.assertIn("running_score_mismatch", errors)
        self.assertNotIn("final_score_mismatch", errors)
        self.assertNotIn("home_kill_shots", stats)

    def test_duplicate_and_missing_are_rejected(self):
        item = fixture()
        item["plays"].insert(3, item["plays"][2])
        errors, _, _ = score_events(item)
        self.assertIn("duplicate", errors)
        item["plays"] = None
        self.assertEqual(score_events(item), (["no_scoring_array"], [], {}))


class SourceTests(unittest.TestCase):
    def test_polls_require_complete_rank_sets_and_preserve_ties(self):
        self.assertTrue(completeness(list(range(1, 26)) + [25, 25]))
        self.assertTrue(completeness(list(range(1, 23)) + [22, 24, 25]))
        self.assertFalse(completeness(range(1, 25)))
        self.assertFalse(completeness(list(range(1, 10)) + list(range(11, 26))))

    def test_bracket_rejects_missing_regions(self):
        with self.assertRaisesRegex(ValueError, "regional semifinal"):
            build(2013, {"regions": {}, "semifinal_pairs": []}, None)

    def test_conference_advance_is_not_a_played_game(self):
        match = classify(dict(headline="ACC tournament - Quarterfinal, advances due to uncontested game",
                              status="final", tournament_id="3"), "ACC tournament", "3")
        self.assertEqual((match["tournament"], match["round"], match["status"]),
                         (True, "quarterfinal", "advance_without_play"))
        control = classify(dict(headline="", status="final", tournament_id="", neutral=True), "ACC tournament", "3")
        self.assertFalse(control["tournament"])

    def test_exact_scheduled_cutoff_and_unknown_completion(self):
        self.assertEqual(counts_before_forecast("2021-03-14T22:00Z","2021-03-14T22:00Z"),
                         "scheduled_at_or_after_forecast")
        self.assertEqual(counts_before_forecast("2021-03-14T20:30Z","2021-03-14T22:00Z"),
                         "scheduled_before_forecast_unverified_completion")

    def test_identity_requires_season_box_corroboration(self):
        row = dict(player_id="13", display_name="Carlos Jurgens", minutes="37", points="11")
        self.assertEqual(match_player([row], "Carlos Jürgens", [row], 11, 37)[1], "same_season_box_corroborated")
        self.assertEqual(match_player([row], "Carlos Jürgens", [row], 12, 37)[1], "box_line_disagrees")
        self.assertEqual(match_player([row], "Carlos Jürgens", [], None, None)[1], "same_season_team_candidate_only")

    def test_box_score_points_and_dnp_reconciliation(self):
        good = dict.fromkeys(STATS, 0)
        good.update(fg_made=1, fg_attempted=1, fg3_made=1, fg3_attempted=1,
                    points=3, minutes=10, dnp_flag=False)
        frame = pd.DataFrame([good, dict(good, points=2), dict(good, dnp_flag=True)])
        self.assertEqual(check_stats(frame).tolist(), [True, False, False])


if __name__ == "__main__":
    unittest.main()
