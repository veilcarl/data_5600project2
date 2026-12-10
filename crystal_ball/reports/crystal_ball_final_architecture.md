# NCAA Crystal Ball — Final research architecture (Phase 14F)

**Status:** Completed frozen reconstructed retrospective evaluation; private research release. Not production-approved and not an independent test. No model selection or parameter changes after historical scoring.

## 1. Objective and decision

Estimate a probability distribution over the complete men's NCAA tournament bracket at the pre-tournament forecast origin. The principal research objective is championship log loss. Round advancement, individual slot-conditional game performance and full realized-bracket log loss are separate secondary objectives. The original three-predictor ridge championship regression (B12) and seed-only regression are standalone benchmarks; learned efficiency and comprehensive MacFax matchups are joint bracket baselines.

Keep the two primary lanes selected before retrospective evaluation:

- **Academic:** `A_primary` = MacFax comprehensive matchup ridge + CB14 championship ridge with productive-depth × learned opponent-burden interaction.
- **Deployment research candidate:** `L_primary` = MacFax comprehensive matchup ridge + CB13 hybrid PCA championship ridge. AP-free does not mean licensed or production-ready.
- Retain `A_PCA_full_tilt` (CB12) as the championship-loss challenger and `A_reference` (efficiency + CB01) as the compact benchmark. Do not promote either based on the 2022–2026 scores. The benchmark's stronger game and round results are substantive findings, not reasons to change the frozen primary designation.

## 2. Data lineage and validity

Development: 2005–2021, excluding 2020, 16 tournaments, 1,070 entrants. Historical evaluation: 2022–2026, 5 tournaments, 340 entrants, 335 competitive games. The cancelled 2020 season is used only as an eligible prior-production donor where applicable.

The legacy v3 pipeline was confirmed contaminated in all 21 tournament seasons. Its shared full-season national averages included at least 2,533 post-cutoff games and 340,358 possession-side credits; the WAB manager also resolved post-tournament opponent ratings. Original Phase 14A parameters, original intakes and legacy scores are retained only for audit. They must not be used for final prediction or as valid point-in-time performance estimates.

Phase 14R reconstructed both development and historical inputs from 107,018 eligible D1 games with paired boxes, with a consistent conservative stored-date rule: strictly before Selection Sunday, valid final, positive unequal scores, no known administrative/unplayed result. The reconstruction excluded 233 same-date finals. National averages, efficiencies, four factors, SOS, WAB, tempo, residuals, Trapezoid and player-quality inputs were recalculated under the documented eligible scopes. Independent mutation checks rejected future, same-day, administrative and unplayed synthetic games without changing outputs; an eligible earlier game changed the outputs. Mean absolute entrant AdjEM change: 0.170 development and 0.191 historical; 25 Trapezoid classifications changed. This difference combines leakage remediation and other method/coverage changes and is not an isolated leakage-effect estimate.

The historical archives are retrospective and cannot certify first availability timestamps, all player identity/membership records, or provider corrections. The research rating method differs from production (including pace, elevation, and BPR-prior choices). Six development bracket editions are retrospective topology reconstructions. The original intake gates remain closed. The corrected historical research evaluation was separately authorized; its predictor source remains uncertified.

## 3. Input contract and feature pools

Canonical keys: `season`, `team_id`. Static inputs are the exact 21 columns below. Announced bracket teams/slots are separate (`season,team_id,region,seed` and `season,slot,stage,a,b`). No labels or actual future matchups belong in the forecast intake. Follow the Phase 14R feature dictionary and source rules for units and gates, not substitute production columns of similar names.

| Pool | Features |
|---|---|
| B — academic compact (7) | `log_seed`, `ap_poll_week6`, `ap_ranked`, `ft_pct`, `raw_under10`, `inside_trapezoid`, `pre_unranked_top2` |
| M — MacFax compact (5) | `adj_em`, `log_seed`, `ft_pct`, `raw_under10`, `inside_trapezoid` |
| F — MacFax comprehensive (17) | M plus `wab_z`, `sos_rank`, `games_played`, `adj_drb_pct`, `adj_orb_pct`, `adj_opp_tov_pct`, `game_recent10_change`, `pq_rotation`, `pq_cast`, `pq_depth`, `pq_dispersion`, `pq_retained` |
| H — academic path (9) | B plus `d_em_region_elite`, `x_em_burden` |
| Additional static contract field | `tournament_seed` (identity/topology parity) |

Union of B and F plus `tournament_seed` is 21 static fields. AP rank 26 denotes verified unranked; distinguish unverified data from unranked. `d_em_region_elite` counts other teams in the same announced region at or above the field's tenth-highest corrected AdjEM. `x_em_burden` is the mean conditional expected opponent AdjEM across six main rounds under a learned efficiency bracket, not a realized path or a reach-weighted total. Rebuild both from the announced graph; use the frozen learned efficiency slope for new forecasts. `x_em_log_champ` is also generated as a diagnostic, but not a finalist predictor.

Player PQ200 is per-40 box production (points + rebounds + assists + steals + blocks − missed FG − missed FT − turnovers) shrunk by 200 minutes to the eligible national minute-weighted mean. Rotation membership uses 20% of available individual minutes; preserve dual 90% coverage gates, prior-season linkage and feature dictionary. PQ200 is not lineup RAPM/BPR. No BPR, injury, elevation, travel, or Kill Shot feature is required by the frozen models.

## 4. Fitting and prediction algorithms

Championship model: ridge-penalized Bernoulli logistic regression on entrant-level binary title outcomes. Objective is summed binary negative log likelihood plus ||beta||²/(2C), with intercept unpenalized. Normalize sigmoid scores within a tournament: p_i = sigmoid(eta_i) / sum_j sigmoid(eta_j). This is not a fitted categorical softmax model. All training medians, means, scales, interaction transforms, PCA parameters and coefficients live in `fitted_parameters.json`; never estimate them on the forecast field. Training-only fallback median is zero if a column has no finite values; zero-variance scale is one. Inference applies serialized transformations exactly.

| Championship model | Specification |
|---|---|
| Seed | log seed ridge |
| B12 | AdjEM, WAB z, SOS rank ridge |
| CB01 | B ridge, C=.3 |
| CB05 | M ridge, C=.3 |
| CB09 | H ridge |
| CB12 | Standardized H → unwhitened PCA → ridge |
| CB13 | Protect M; standardize and compress remaining 12 F columns with unwhitened PCA; ridge on protected plus PC scores |
| CB14 | H + PQ depth main effect + standardized depth × burden interaction; ridge |
| CB15 | H + standardized Trapezoid × burden interaction; ridge |

Interactions preserve both main effects. Standardize product columns using training moments after standardizing parent predictors. CB13 uses a within-0.05 inner-loss parsimony rule; CB12 uses minimum inner loss. The actual fitted C values, PCA component counts and coefficients are in the frozen bundle, not the aggregate summaries; do not guess them.

Matchups: efficiency baseline p(i beats j)=sigmoid(b*(AdjEM_i−AdjEM_j)), nonnegative learned b. Comprehensive MacFax uses F, fold-local imputation and standardization, antisymmetric ridge logistic p(i beats j)=sigmoid(beta·(z_i−z_j)), no intercept. Tune via tournament-grouped loss and the within-0.005 rule. Learned path fits exclude the feature season from training and restrict to past seasons in forward validation.

Calibration: game temperature T_g scales logits by 1/T_g; championship temperature T_c transforms normalized p_i into p_i^(1/T_c)/sum_j p_j^(1/T_c). Inner out-of-fold calibration forecasts refit tuning within each training split. Nested blend minimizes inner championship loss subject to game-loss increase ≤.005 and round-loss increase ≤.002 relative to calibrated base; these are inner criteria, not guarantees. Final calibration folds: 2018, 2019, 2021. All corrected nested finalists selected weight 1.0; title temperature .65 is at grid boundary, an acknowledged limitation.

## 5. Coherent bracket probability architecture

Propagate base matchup probabilities over the announced directed acyclic bracket using subtree winner distributions. Let P(B) denote the probability of a complete legal bracket B, b_i its base champion probability and c_i calibrated standalone championship probability. For blend w, set q_i=(1−w)b_i+w c_i and define Q(B)=P(B) q_champ(B)/b_champ(B). The ratio is well defined on positive base support. This preserves conditional distributions of brackets given their champion and exactly enforces the chosen title marginal. Inside/outside propagation yields stage probabilities and slot-conditional winning probabilities. Use the exact top-down sampler: sample champion from q, then recursively sample each opposing subtree winner conditional on the parent winner under the base law. Do not independently sample reconciled slot-conditional game probabilities. They are not live odds conditioned on all earlier results.

For the evaluated 68-team format, advancement masses must equal 64, 32, 16, 8, 4, 2, 1; probabilities must be finite, bounded and nonincreasing by round. Every slot's meeting probability mass sums to one, and title probabilities equal the reconciled target. Use exact propagation for published marginals; Monte Carlo is verification and coherent bracket generation. Phase 14D verified 800,000 draws (20,000 per distinct configuration per edition), max discrepancy 0.01157535, max stage mass error 2.13e-14 and zero monotonicity error. A future format change requires an explicit new topology contract and validation; do not silently assume 68 teams.

## 6. Frozen joint configurations

| Finalist | Base | Title | w | Game T | Title T |
|---|---|---|---:|---:|---:|
| A_primary | MacFax | CB14 | 1 | 1.25 | .65 |
| A_full_tilt | MacFax | CB14 | 1 | 1.25 | .65 |
| A_PCA | MacFax | CB12 | .75 | 1.25 | .65 |
| A_PCA_nested | MacFax | CB12 | 1 | 1.25 | .65 |
| A_PCA_full_tilt | MacFax | CB12 | 1 | 1.25 | .65 |
| L_primary | MacFax | CB13 | 1 | 1.25 | .65 |
| L_compact | MacFax | CB05 | 1 | 1.25 | .65 |
| A_reference | efficiency | CB01 | 1 | 1.10 | .65 |
| R_efficiency | efficiency | none | 0 | 1 | — |
| R_macfax | MacFax | none | 0 | 1 | — |

Ten names, eight distinct configurations: A_primary=A_full_tilt and A_PCA_nested=A_PCA_full_tilt in the final fitted release. Earlier fold-specific weights varied, so their development results need not coincide.

## 7. Evidence summary

Corrected development validation (full LOSO/forward championship log loss): B12 raw 2.472785/2.545221; A_primary 1.893859/1.805724; A_PCA_full_tilt 1.739945/1.849165; A_reference 1.975042/1.858452; L_primary 1.937930/1.986558; R_efficiency 2.363636/2.522964; R_macfax 2.222222/2.175293. Full forward predicts eight eligible later development seasons from earlier seasons only. LOSO and corroborated-window results are complementary development checks, not independent validation.

Historical reconstructed evaluation (equal season means; lower is better except accuracy):

| Distinct finalist | Game loss | Round loss | Title loss | Full bracket loss | Game accuracy | Mean champ rank | Top 1 | Top 5 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A_PCA_full_tilt | .556028 | .230877 | 1.480958 | 36.781960 | .692537 | 2.2 | 2/5 | 5/5 |
| A_primary | .555702 | .232430 | 1.508250 | 36.809252 | .683582 | 2.0 | 3/5 | 5/5 |
| A_reference | .540899 | .226492 | 1.624172 | 35.871620 | .713433 | 2.2 | 3/5 | 5/5 |
| A_PCA | .555903 | .232468 | 1.629958 | 36.930961 | .692537 | 2.2 | 2/5 | 5/5 |
| L_compact | .556503 | .234540 | 1.697111 | 36.998114 | .692537 | 2.4 | 2/5 | 5/5 |
| L_primary | .552058 | .232633 | 1.730822 | 37.031824 | .686567 | 2.6 | 3/5 | 4/5 |
| R_efficiency | .544498 | .231526 | 2.183573 | 36.481346 | .704478 | 3.6 | 0/5 | 4/5 |
| R_macfax | .567691 | .242812 | 2.423903 | 38.035275 | .683582 | 4.8 | 0/5 | 4/5 |

Standalone B12 raw/calibrated title loss 2.149985/2.061645; seed raw/calibrated 2.375350/2.508218. A_primary improved title loss against R_macfax all five seasons (mean −.915653; descriptive paired interval [−1.443535,−.446398]). Its game and round averages were worse than R_efficiency but better than R_macfax; its full bracket loss was worse than R_efficiency. L_primary improved title loss against R_macfax four of five seasons (−.693081, interval [−1.263466,.008203]); its conditional game and round averages were worse than R_efficiency. A_reference had best game, round and full bracket loss among evaluated joint configurations. These are distinct objectives; do not claim universally superior matchups or bracket predictions from championship gains. No causal inference about feature effects or isolated interaction improvement is established.

Metrics: title log loss = −log probability assigned to actual champion; title Brier = sum over field of squared errors. Round loss/Brier average binary scores over entrants and six main advancement stages R32 through champion; R64 scored separately. Conditional game scores evaluate the actual meeting at its announced slot; full joint loss is −log P(B_actual) − log(q_actual_champ/b_actual_champ), not the sum of tilted slot-conditional game losses. All overall means equally weight tournaments. Season-paired bootstrap intervals use only five clusters and are descriptive, unadjusted for multiple comparisons. Earlier legacy work inspected historical championship outcomes; this is not an independent test, despite the corrected forecast freeze preceding this evaluation.

## 8. Reproducibility and release pins

Paths relative to regression repository `crystal_ball/data/raw/`:

| Artifact | SHA-256 |
|---|---|
| `phase14_remediation_v1/release_verification.json` | `1da0b7cfa22bd7e2c17b5570cc027c03891469f9c1f1cef41f5fb8acd4d912fa` |
| `phase14_revalidation_v1/run_manifest.json` | `2856027910ee13600e376bc5635dac1a340060fa0d5119f2b8717250cd7c8908` |
| `phase14_corrected_finalists_v1/finalist_protocol.json` | `8672348d633cc3026b91e516e33d55b8ba42855596e5c07dc0dc48ff18684d84` |
| `phase14_corrected_finalists_v1/fitted_parameters.json` | `e2d6c6d21e99d91ae646e3307957e70bcb593b8fb9506ca0e1e71e798b61574d` |
| `phase14_corrected_finalists_v1/historical_research_contract.json` | `ef27b7347956cebd51f443c416f490a66c00c939d0f7a96b419477e72af191c9` |
| `phase14_historical_forecasts_v1/forecast_release/run_manifest.json` | `f21004be9d0a14535c6f01c5f706997808f1af7abaa6ec7178059b4cfa5c5b99` |
| `phase14_historical_evaluation_v1/evaluation_release/run_manifest.json` | `03777fa9f3fddba7210b51cb61f31ca3e41f35a65e4563e79250179ef75745f2` |

Final evaluation source ledger: 268 pinned compact results from 2022–2025 and 67 separately verified 2026 supplement records; pinned detailed source agreed on overlap but contained no additional 2026 outcomes. The complete 335-slot realization and 340 entrant labels were cross-checked against the existing v3 advancement labels (not v3 predictors). 50 joint model-season and 90 standalone model-season scores; 350 stage score rows. The two fitted alias pairs produced equal scores. No refitting or lane switching. Local manifests report Python 3.14.3, NumPy 2.5.4, pandas 3.1.0, SciPy 1.18.1, scikit-learn 1.9.1 for fitting. Use the final notebooks `crystal_ball_corrected_revalidation.qmd`, `crystal_ball_corrected_freeze.qmd`, `crystal_ball_historical_forecasts.qmd`, and `crystal_ball_historical_evaluation_v3.qmd`. Preserve existing releases; do not rerender into occupied frozen release directories.

## 9. Proposed 2027 prospective protocol and deployment gates

This is a research release, not a MacFax production patch. Retain the current primary lane designations and parameters for a prospective test; any later new training vintage or architecture must be separately versioned and declared before its outcomes. Verify actual tournament format and graph. Before release: approve data-use rights and licensing (including restricted Kaggle inputs/derivatives and external source terms), establish the same cutoff-filtered research rating pipeline or separately validate production parity, preserve the prior-stored-date eligibility policy, snapshot all input/source records and first-known timestamps, pin code/config/feature dictionaries/model bundle, and validate schema, coverage, identities, brackets and numerical invariants. Do not silently replace PQ200 with BPR or corrected research ratings with live production ratings. Stop on unavailable required features outside the frozen missingness policy or unresolved identity/graph mismatches.

Freeze the pre-tournament predictions with manifest and timestamp before play, store privately or publish only after rights review. Outputs may include title and advancement probabilities, slot meeting probabilities, conditional slot odds and coherent simulated brackets. Live updates require a separate conditional inference contract. After the tournament, independently verify results, hash the sources and run the predeclared scoring suite without tuning or model switching. Record the prospective result regardless of performance. Keep research and deployment gates distinct. No production change is authorized by this document.

## 10. Documentation provenance and limitations

This Phase 14F document is a synthesis of the supplied Phase 14R technical report, independent validation and release manifest; corrected revalidation and freeze summaries/manifests; the actual corrected freeze, forecast and evaluation notebook implementations; and the supplied Phase 14E local review summary and manifest. Hashes above are pins reported by the user's local execution, not newly computed from unavailable private artifacts. No local model bundle, forecast CSV, evaluation CSV or calibration image was provided for independent rerunning in this documentation step. Review against the repository before submission. Do not commit or distribute restricted raw data, individual forecasts, model parameters or derived outputs without reviewing the applicable permissions. Final report should use corrected evidence and include the remediation chronology, with old scores explicitly labeled contaminated/audit-only.
