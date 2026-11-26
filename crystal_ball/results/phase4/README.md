# NCAA Crystal Ball — Phase 4

Run from repository root after Phases 1–2.

```bash
uv run python crystal_ball/scripts/04_predictor_experiments.py
```

Requires Phase 2 script alongside the new script; Phase 1 development parquet and source CSV; Phase 2 season_scores.csv and run_manifest.json; numpy, pandas, scipy, scikit-learn, statsmodels, polars and matplotlib.

## Outputs
- predictor_experiments.csv: combined results; separate category leaderboards also supplied.
- experiment_inventory.csv: model definitions, matched baseline and historical window.
- season_scores.csv and paired_losses.csv: individual tournament metrics and comparisons.
- nested_choices.csv: inner-selected specification and penalty per outer fold.
- compact_diagnostics.csv, fold_coefficients.csv and coefficient_stability.csv: ridge coefficients and VIF.
- paired_bootstrap_descriptive.csv: exploratory resampling intervals, not confirmatory inference.
- phase2_replay.csv and run_manifest.json: provenance and reproducibility.
- figures/: five generated plots.

A = AdjEM + log seed; R = AdjEM + WAB z + raw SOS rank. BASE models use C=0.3. TUNED models tune C among 0.03, 0.3, 3. Fixed experiments use the matched fixed reference, tuned compact/nested use tuned R. Restricted historical windows have distinct validation dates and matched refits. AP unranked is encoded 26 with a ranked indicator. Roster data flagged poor/partial or censored is masked and imputed from the training-fold median; no teams deleted. Conference is a categorical predictor; one-hot encoded. Nested selection searches 22 compact/reference feature sets x 3 penalties; conservative rule allows 0.05 nats above inner best, preferring fewer input columns then stronger penalty. These models are exploratory because Phase 3 examined the development outcomes. No 2022–2026 outcomes used.
