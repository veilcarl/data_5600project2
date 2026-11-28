"""Test data boundaries, comparable benchmarks and nested evaluation invariants."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"scripts/phase5_integration_v1"))
from evaluate import choose, fill_scale, outer
from settings import GRID, KEY, LEAD, OUT, RAW, YEARS, check_field, h, read


class Phase5IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pred = read(RAW/"development_predictors.csv")
        cls.inv = json.loads((OUT/"frozen_inventory.json").read_text())

    def test_training_only_transform(self):
        a = np.array([[1., np.nan], [3., np.nan], [np.nan, np.nan]])
        z = np.array([[np.nan, np.nan], [30., 7.]])
        train, holdout = fill_scale(a,z,"median")
        self.assertEqual(holdout[0].tolist(),[0.,0.])
        self.assertEqual(holdout[1,1],7.)
        other_train, _ = fill_scale(a,z*100,"median")
        np.testing.assert_array_equal(train,other_train)

    def test_conservative_rule_and_boundary(self):
        candidates=[(2.,5,.3,"best"),(2.04,3,.3,"small"),(2.049,3,.03,"small_strong"),(2.051,1,.03,"outside")]
        exact, near = choose(candidates,.05)
        self.assertEqual(exact[-1],"best")
        self.assertEqual(near[-1],"small_strong")

    def test_forward_folds(self):
        folds=outer(YEARS,"forward",8)
        self.assertEqual(len(folds),8)
        for training, (evaluation,) in folds:
            self.assertEqual(training,tuple(y for y in YEARS if y < evaluation))
            self.assertTrue(all(t<evaluation for t in training[-3:]))

    def test_exact_fields_labels_and_dictionary(self):
        check_field(self.pred)
        self.assertEqual(len(self.pred.columns),167)
        defs=read(OUT/"feature_dictionary.csv")
        self.assertEqual(set(defs.feature),set(self.pred.columns)-set(KEY))
        self.assertFalse(set(self.pred)&{"champion","made_f4","f4","y"})
        labels=read(RAW/"evaluation_labels.csv")
        self.assertTrue(labels[KEY].equals(self.pred[KEY]))
        self.assertEqual(labels.groupby("season").y.sum().tolist(),[1]*16)
        self.assertEqual(labels.groupby("season").f4.sum().tolist(),[4]*16)

    def test_fixed_inventory_and_usage_boundaries(self):
        self.assertEqual(h(RAW/"development_predictors.csv"),self.inv["predictors_sha256"])
        self.assertFalse(self.inv["labels_loaded"])
        self.assertEqual(self.inv["ridge_grid"],list(GRID))
        defs=read(OUT/"feature_dictionary.csv").set_index("feature")
        for pool, names in self.inv["nested_pools"].items():
            for name in names:
                groups=set(defs.loc[self.inv["specs"][name]["columns"],"family"])
                self.assertNotIn("L", groups)
                if pool=="macfax_only":
                    self.assertFalse(set("ABCHIJK")&groups)
                if pool=="ap_free":
                    self.assertNotIn("K",groups)
        self.assertEqual(len(self.inv["specs"]),293)

    def test_poll_unranked_is_confirmed(self):
        states = read(RAW/"entrant_availability.csv")
        for feature in ("pre_rank","ap_poll_week6"):
            poll=states[states.feature.eq(feature)].merge(self.pred[KEY+[feature]],on=KEY,validate="one_to_one")
            self.assertTrue(poll.status.eq("genuine_unranked").equals(poll[feature].eq(26)))
            self.assertTrue(poll[feature].notna().all())

    def test_full_fields_and_probability_closure_for_every_outer_score(self):
        observed=read(RAW/"probability_denominator_checks.csv")
        self.assertEqual(len(observed),6904)
        self.assertTrue(observed.season.isin(YEARS).all())
        self.assertTrue(observed.entrants.eq(observed.season.le(2010).map({True:65,False:68})).all())
        self.assertLess(observed.probability_sum_error.max(),1e-12)
        pairs=read(OUT/"season_paired_differences.csv")
        self.assertEqual(len(pairs),len(observed))

    def test_benchmark_match(self):
        benchmark=json.loads((OUT/"benchmark_validation.json").read_text())
        self.assertEqual(benchmark["compared_outer_seasons"],336)
        self.assertEqual(benchmark["maximum_discrepancy"],0.)
        expected=read(OUT/"benchmark_reproduction.csv").query("model == @LEAD").set_index("validation").log_loss
        actual=read(OUT/"fixed_leaderboard.csv").query("model == @LEAD").set_index("validation").log_loss
        np.testing.assert_allclose(actual.loc[expected.index],expected,rtol=0,atol=1e-10)

    def test_snapshot_and_descriptive_counts(self):
        rows=read(OUT/"snapshot_feature_differences.csv")
        self.assertEqual(set(zip(rows.earlier,rows.later)),{("A","B"),("B","C")})
        counts=read(OUT/"historical_hypothesis_counts.csv").groupby("feature")[["entrants","champions","final_four"]].sum()
        self.assertTrue(counts.entrants.eq(1070).all())
        self.assertTrue(counts.champions.eq(16).all())
        self.assertTrue(counts.final_four.eq(64).all())


if __name__=="__main__":
    unittest.main()
