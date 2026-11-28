"""Focused validation of cutoff, scoring and the permitted Kaggle feature builders."""
import datetime as dt
import sys
import unittest
from pathlib import Path

import pandas as pd

SCRIPTS=Path(__file__).resolve().parents[2]/"scripts/phase5_expansion_v1"
sys.path.insert(0,str(SCRIPTS))
from ap_predictors import poll_features
from cutoff import adjudicate, parse
from kaggle_brackets import validate_graph
from kaggle_conference import tournament_graph
from kaggle_coaches import assigned, historic_rounds
from kaggle_games import box_valid
from massey_ordinals import aggregate, review_year
from player_quality import above_quality, gate, qualify, shrink
from replay import choose, identity


class CutoffTests(unittest.TestCase):
    def test_start_is_not_completion(self):
        stamp=parse("2021-03-14T22:00Z")
        self.assertEqual(adjudicate("2021-03-14","2021-03-14",stamp,parse("2021-03-14T17:00Z"),None)[0],"unresolved")
        self.assertEqual(adjudicate("2021-03-14","2021-03-14",stamp,parse("2021-03-14T17:00Z"),
                                   parse("2021-03-14T21:00Z"))[0],"include")
        self.assertEqual(adjudicate("2021-03-14","2021-03-14",stamp,None,stamp,True)[0],"unresolved")

    def test_non_ambiguous_prior_and_future(self):
        stamp=parse("2021-03-14T22:00Z")
        self.assertEqual(adjudicate("2021-03-13","2021-03-14",stamp,None,None)[0],"include")
        self.assertEqual(adjudicate("2021-03-15","2021-03-14",stamp,None,None)[0],"exclude")


class ReplayTests(unittest.TestCase):
    def test_identity_preserves_zero_and_excludes_database_key(self):
        row=dict(season=2005,source="espn",source_game_id="a",date="2005-03-11",
                 home_team_id=1,away_team_id=2,home_score=2,away_score=0)
        self.assertEqual(identity(dict(row,game_id=9)),identity(dict(row,game_id=11,away_score="0")))
        self.assertEqual(identity(row)[-1],"0")

    def test_valid_snapshot_disagreement_quarantines(self):
        self.assertEqual(choose(("valid",[],{"home_kill_shots":1},("a",)),
                                ("valid",[],{"home_kill_shots":2},("b",)))[:2],
                         ("quarantined","valid_sequence_disagreement"))

    def test_missing_has_no_kill_shot_values(self):
        self.assertEqual(choose(("missing",["no_scoring_array"],{},()),
                                ("unavailable",[],{},()))[-1],{})


class SourceTests(unittest.TestCase):
    def test_tree_rejects_duplicate_entrant(self):
        with self.assertRaises(ValueError):
            validate_graph({"a":"1","b":"2","c":"3"},{"r":("a","a"),"final":("r","b")},"final")

    def test_historical_results_used_for_prior_coach_rounds(self):
        result={"WTeamID":"1","LTeamID":"2","DayNum":"154"}
        self.assertEqual(historic_rounds({"W01":"1","X01":"2"},{"R6CH":("W01","X01")},[result]),[(6,result)])
        records={(2005,"1"):[(0,95,"a"),(96,154,"b")]}
        self.assertEqual(assigned(records,2005,"1",132)[0][2],"b")

    def test_no_contest_can_close_graph_without_adding_played_game(self):
        played=[("a","b",1),("c","d",1)]
        self.assertIsNone(tournament_graph(played)[0])
        self.assertEqual(tournament_graph(played,[("a","c",2)])[0],"a")
        self.assertEqual(len(played),2)

    def test_bad_team_score_cannot_fill_a_box(self):
        from kaggle_games import BOX
        row={f"W{f}":"0" for f in BOX}
        row.update(WFGM="1",WFGA="3",WScore="2")
        self.assertTrue(box_valid(row,"W"))
        row["WScore"]="0"
        self.assertFalse(box_valid(row,"W"))

    def test_poll_ranking_changes_preserve_unranked(self):
        first=dict(ranking_status="ranked",rank="25",poll_completeness="complete",votes_points="70",
                   votes_source="a",published_on="2020-11-02",poll_record_book_date="",ranked_field_source="a",
                   publication_or_adjudication_source="a")
        next_poll=dict(first,ranking_status="unranked",rank="",votes_points="")
        outcome=poll_features(first,next_poll)
        self.assertIsNone(outcome["ranked_change_preseason_minus_week6"])
        self.assertEqual(outcome["rank_transition"],"ranked_to_unranked")

    def test_ordinal_guard_and_missingness(self):
        ids={"1":"10","2":"20"}
        rows=[("2005",str(d),"X",kid,str(i)) for d in (100,128,132,133)
              for i,kid in enumerate(ids,1)]
        cover,valid=review_year(2005,rows,set(ids),ids,132)
        self.assertEqual(cover[0]["latest_guarded_complete_day"],128)
        self.assertIsNone(aggregate(valid[:1],{"X"})["consensus_median"])

    def test_player_rotation_shrinkage_and_above_baseline(self):
        self.assertEqual(shrink(20,200,10),15)
        self.assertTrue(qualify(85,425))
        self.assertFalse(qualify(84,425))
        self.assertEqual(above_quality(pd.Series([5,15]),10,pd.Series([200,200])).tolist(),[0,25])
        self.assertFalse(gate(.95,.899))


if __name__=="__main__":
    unittest.main()
