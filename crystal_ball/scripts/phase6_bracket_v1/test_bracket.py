"""Focused Phase 6 tests for topology, probability math, and data boundaries."""
import io
import unittest

import numpy as np
from scipy.special import expit

from phase6 import KEY, OLD, OUT, P5_PREDICTORS, PRIVATE, STAGES, STAGE_TOTALS, YEARS, h, js, read, restrict_rows
from bracket import Bracket, Node, assert_probabilities, graph_data
from experiments import inner_folds, resolve_columns
from pairwise import NO_CONTEST, fit_slope, pair_scope


class Phase6Tests(unittest.TestCase):
    def test_hand_calculation_and_simulation(self):
        g=Bracket(("a","b","c","d"),(Node("s1",0,"a","b"),Node("s2",0,"c","d"),Node("root",1,"s1","s2")))
        score=[np.log(3),0,0,0]
        actual=g.propagate(score,1)[0]
        np.testing.assert_allclose(actual[:,-1],[.5625,.125,.15625,.15625],atol=1e-14)
        np.testing.assert_allclose(g.simulation(np.array(score),1,50000),actual[:,-1],atol=.008)
        assert_probabilities(actual,(2,1))
        self.assertEqual(g.matchup("a","c"),"root")
        self.assertEqual(g.matchup("a","b"),"s1")

    def test_play_in_unconditional_advancement(self):
        g=Bracket(("a","b","c"),(Node("play",0,"a","b"),Node("main",1,"play","c")))
        p,conditional,_,_=g.propagate([0,0,0],0)
        np.testing.assert_array_equal(p,[[.5,.25],[.5,.25],[1,.5]])
        np.testing.assert_array_equal(conditional[:,1],[.5,.5,.5])
        self.assertTrue(np.isnan(conditional[2,0]))

    def test_bad_graphs_are_rejected(self):
        with self.assertRaises(AssertionError):
            Bracket(("a","b","c"),(Node("play",0,"a","b"),Node("main",1,"play","b")))
        with self.assertRaises(AssertionError):
            Bracket(("a","b","c"),(Node("play",0,"a","main"),Node("main",1,"play","b")))

    def test_all_equal_strength_and_impossible_opponents(self):
        for year,(g,team,_) in graph_data().items():
            p,_,_,_=g.propagate(np.zeros(len(g.teams)),0.)
            assert_probabilities(p)
            np.testing.assert_array_equal(p[:,-1],np.where(team.play_in_slot.notna(),1/128,1/64))
            for t in g.teams:
                possible=[i for _,sib in g.route(t) for i in g.leaves[sib]]
                self.assertEqual(len(possible),len(set(possible)))
                self.assertEqual(set(possible),set(range(len(team)))-{g.index[t]})

    def test_outcome_reader_does_not_parse_reserved_fields(self):
        class Fake:
            def open(self,**kwargs):
                # The reserved rows deliberately violate the expected schema.
                return io.StringIO("Season,Foo,Bar\n2022,x\n2019,a,b\n2026,?\n2020,?\n")
        self.assertEqual(list(restrict_rows(Fake())),[{"Season":"2019","Foo":"a","Bar":"b"}])
        with self.assertRaises(AssertionError):
            list(restrict_rows(Fake(),(2022,)))

    def test_antisymmetry(self):
        s=fit_slope(np.array([-1.,2.,4.]),1.)
        d=np.array([-10.,0.,8.])
        np.testing.assert_allclose(expit(s*d)+expit(-s*d),1.,atol=1e-14)
        self.assertGreater(s,0)
        self.assertEqual(fit_slope([-3.,-2.],1.),0.)

    def test_administrative_advancement_and_outcome_counts(self):
        game=read(PRIVATE/"development_slot_outcomes.csv")
        target=read(PRIVATE/"development_round_outcomes.csv")
        admin=game[game.administrative]
        self.assertEqual(len(game),1054)
        self.assertEqual(len(admin),1)
        self.assertEqual(admin.iloc[0][["season","winner","loser"]].tolist(),[NO_CONTEST[0],*map(int,NO_CONTEST[1:])])
        self.assertTrue((target.groupby("season")[list(STAGES)].sum().to_numpy()==STAGE_TOTALS).all())
        self.assertTrue(target[target.season.eq(2021)&target.team_id.eq(int(NO_CONTEST[1]))].r32.item())

    def test_fold_audit_includes_training_crossfit_and_validation(self):
        fit=read(PRIVATE/"fold_pairwise_fit_scopes.csv").fillna({"train_years":""})
        contexts=read(PRIVATE/"downstream_fit_contexts.csv")
        audit={(r.strength,r.season,r.validation,tuple(int(t) for t in r.train_years.split("|") if t)):r.fit_status
               for r in fit.itertuples()}
        for r in contexts.itertuples():
            tr=tuple(map(int,r.train.split("|")))
            te=tuple(map(int,r.test.split("|")))
            self.assertFalse(set(tr)&set(te))
            for y in tr+te:
                scope=pair_scope(tr,y,r.mode)
                self.assertIn((r.kind,y,r.mode,scope),audit)
                self.assertNotIn(y,scope)
                if r.mode=="forward":
                    self.assertTrue(all(t<y for t in scope))
                    if len(scope)<2:
                        self.assertEqual(audit[r.kind,y,r.mode,scope],"fixed_early_fallback")
        picks=read(OUT/"nested_fold_choices.csv")
        forward=picks[picks.validation.eq("forward")]
        self.assertTrue(forward.latest_inner_validation_year.lt(forward.season).all())
        self.assertTrue((picks.inner_loss-picks.inner_minimum<=.0500000001).all())
        for a,z in inner_folds(YEARS[:8],"forward",np.array(YEARS)):
            self.assertLess(max(a),min(z))

    def test_full_field_and_frozen_predictors(self):
        sums=read(PRIVATE/"championship_probability_checks.csv")
        self.assertTrue(sums.season.isin(YEARS).all())
        self.assertTrue(sums.entrants.eq(np.where(sums.season.le(2010),65,68)).all())
        self.assertLess(sums.abs_error.max(),1e-12)
        pred=read(PRIVATE/"fixed_path_predictors.csv")
        self.assertTrue(pred[KEY].equals(read(P5_PREDICTORS,KEY)))
        self.assertFalse(set(pred)&{"winner","loser","champion","y","f4"})
        self.assertEqual(len(pred),1070)
        inv=js(OUT/"frozen_inventory.json")
        self.assertTrue(all("kill" not in c for s in inv["specs"].values() for c in s["columns"]))
        self.assertEqual(js(OUT/"evaluation_manifest.json")["inventory_sha256"],h(OUT/"frozen_inventory.json"))
        self.assertEqual(js(OUT/"reference_validation.json")["maximum_discrepancy"],0.)
        self.assertEqual(resolve_columns(("ap_poll_week6",)),("ap_poll_week6","ap_ranked"))


if __name__=="__main__":
    unittest.main()
