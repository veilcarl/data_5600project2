# Phase 5 internal diagnostic investigation

Development only: 1,070 entrants, 16 tournaments (2005–2021 except 2020), 81,926 preselection D1 games. Source CSV and raw game hashes match prior manifests. No MacFax edits, database connection, external acquisitions, or reserved outcomes. Prior Phase 5A and Phase 5 internal results are inputs, not overwritten.

## Reproduce from regression repository root

Requires existing 02_baseline_models.py, 04_predictor_experiments.py, 05b_internal_features.py; pandas, numpy, scipy, scikit-learn, matplotlib. No parquet reader needed. Use the default paths from prior phases.

```bash
uv run python crystal_ball/scripts/05c_internal_diagnostics.py
uv run python crystal_ball/scripts/05d_schedule_diagnostics.py
cat crystal_ball/results/phase5_diagnostics/manifest.json
```

The first script creates 232 fixed specifications (some equivalent feature sets named differently for matched references), 104 nested candidate specifications including 38 AP-free, three C values, 16 LOSO and eight forward outer folds. Inner LOSO uses four grouped folds; inner forward uses last three prior seasons with strictly earlier training. Conservative selection is within 0.05 nats of inner minimum, choosing fewer encoded predictors then smaller C. Median imputation and standardization occur within training folds. Scores are normalized sigmoid probabilities, not conditional logistic likelihood. Full fields retained. The second script adds schedule composition and correctly hierarchical tempo interaction controls; it is a separate fixed exploratory sensitivity, not part of nested selection. Use the full CSVs to inspect each season, coefficient and model.

## Principal results

- Prior P03/P06 and their raw-under10 additions reproduced (max error 4.44e-16).
- P06 raw-under10 delta -0.1461 LOSO / -0.1812 forward; venue-adjusted +0.0016 / -0.0070; independent LOO rating proxy -0.0286 / -0.0641. Raw coefficient positive all folds; venue-adjusted effect much weaker. Raw under10 also correlated with volatility, seed and schedule site balance. Not evidence underperformance itself is beneficial.
- Excluding all 181 Selection Sunday games from aggregation yields 1.9548 LOSO / 2.0859 forward for P06 + raw-under10; stored ratings are unchanged so this does not certify exact timestamp validity.
- P06 + inside_trapezoid improves both validation designs (-0.0661 / -0.1246); conference >=4 bids also helps (-0.0619 / -0.0704). Balance floor and four-factor component aggregates generally fail to improve P06. FFI is mostly redundant with AdjEM.
- Best fixed P03_raw_trap 1.863949 LOSO / 1.935887 forward; P03 + raw-under10 + inside-trapezoid. P15_raw_recent top5 in 8/8 forward years. AP-free P05_raw_trap 2.0607 / 2.1566.
- Joint conservative nested 2.078880 / 2.073238; AP-free conservative 2.247875 / 2.190203. Minimum-loss selection worse. Retrospective candidate search means fixed winners and even this outcome-informed nested pool cannot be considered independent confirmation. Descriptive bootstrap intervals do not account for selection or overlapping training.

## Outputs

`diagnostic_features.csv` is predictor-only with season/team keys; `coverage.csv`, `venue_audit.csv`, `correlations.csv`, `seed_profiles.csv`, `champion_profiles.csv` document data and descriptive patterns. `inventory.csv`, `leaderboard.csv`, `season_scores.csv`, `season_predictions.csv` (selected models), `fold_coefficients.csv`, `nested_choices.csv`, `residual_diagnostics.csv`, `residual_fold_diagnostics.csv`, `paired_bootstrap.csv`, `replay.csv` contain model results. Supplementary `schedule_*` files come from 05d. Six PNG figures: threshold LOSO/forward, leaderboard LOSO/forward, residual coefficients, venue estimates.

## Limits and modeling decisions

- Venue fit uses same-season national game data, fixed team-effect ridge penalty 5 and unpenalized home effect; 2005–07 have no neutral flags, 2012–13 have sparse valid neutral boxes. Restrict to 2008 onward and separately omit 2012–13 in supplementary sensitivity. This is not a pregame rating or exact reconstruction of MacFax. LOO game residual is exact for the specified ridge proxy (direct deletion verified on three games per season); other same-season preselection games may occur later than the game under evaluation.
- Thresholds 5/10/15/20, three-point fixed venue effect, quality threshold 90%, and nested tolerance 0.05 are analysis choices. National FFI recomputed with eligible v3 teams and no clipping; the exact scaling of stored FFI is not reconstructed. Trapezoid uses Phase 5A geometry, not a live API lookup. The single product screen is not a full hierarchical interaction; 05d includes both main effects via P06/P05 and tempo. Conference cutoffs are hypotheses, never exclusions. Conference >=4 is screened but not in the nested pool (which uses bid count).
- AP null=26 plus ranked indicator remains provisional. AP-free pool does not use any AP field; resolve poll completeness and rights before adopting or distributing an AP model. The prior source report and current audit do not establish exact cutoff timestamps. No 2022–2026 outcomes used here. External acquisition still pending.
- All model comparisons are development results with only 16 championship events. The analysis cannot determine causality or prospective performance.
