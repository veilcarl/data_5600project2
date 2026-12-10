# NCAA Crystal Ball · Phase 5F integration and evaluation

The leading Phase 5E reference reproduced at **1.8568 LOSO and 1.9261 forward championship log loss**. The best observed fixed additions were conference tournament champion status for LOSO and balanced-panel top-five share for forward validation. The two wins came from different specifications in the fixed screen. Every expanded academic nested selector had higher loss than the leading reference in both validation modes. The forward ranking gain disappeared under a seven-day publication guard. On this development evidence, the original leading specification remains the reference.

The integration contains **1,070 entrants, 16 tournament fields and 165 predictor columns**. Every evaluation retained the full tournament field. The work used 2005–2021, excluding 2020, for development. The 2022–2026 championship outcomes were excluded from this phase. Earlier work in this research process inspected those seasons, so their role here is reserved for later review with that prior exposure documented.

## Release integrity and data coverage

The job verified every SHA-256 and size for the 347 expansion artifacts, the 146 released table schemas, and the pinned v3 and game-scope hashes. Joins use the canonical season and MacFax team ID with duplicate-key and field-size assertions. Sources are explicitly allowlisted. The predictor file contains 65 entrants per year in 2005–2010 and 68 in each subsequent development tournament. Championship and Final Four labels are in a separate ignored file read by evaluation and descriptive counts. The acquisition release and v3 datasets remain intact.

| Representative feature | Available | Interpretation |
| --- | ---: | --- |
| Preseason AP rank or verified unranked | 1,070 | 339 ranked, 731 verified unranked |
| Week 6 AP rank or verified unranked | 1,070 | 359 ranked, 711 verified unranked |
| Preseason vote points | 278 | 61 ranked entrants lack votes, 731 structurally inapplicable |
| Current-program coaching year | 1,066 | Four program stints remain left-censored |
| Independently resolved D1 career length | 42 | Observed seasons otherwise remain lower bounds |
| Prior NCAA wins in untruncated observed careers | 995 | 75 entrant histories carry the pre-1985 boundary flag |
| First played conference tournament result | 1,011 | Source event and incumbent MacFax game agree |
| Complete strict conference tournament performance and rest | 755 | 315 unresolved, incomplete, or structurally inapplicable |
| PQ200 rotation, star and supporting cast | 886 | 184 fail general game/minute quality gates |
| True nonstarter production | 616 | 454 fail the starter-dependent gate |
| Returning or transfer value share | 351 | 376 origins unresolved after the availability checks, 159 prior gate failures and 184 current general gate failures |
| Prior above-baseline value retained | 712 | Eight verified zeros included |
| Balanced and available-system median, four-day guard | 1,070 each | Separate expected and observed rank-system counts |
| Kill Shot margin per 100 possessions, 90% gates | 239 | 212 of these are in the eligible restricted window |

A numeric zero with source support, a bona fide unranked poll entry, structural inapplicability, unknown historical origin, censoring, and game/minute/possession quality failure have separate reason codes. For ordinal AP terms, rank 26 represents verified unranked. The rank-change variable requires a rank in both polls. Missing votes remain missing. Tenure lower bounds can establish that a coach completed at least ten D1 seasons, with shorter bounds left unresolved unless exact history supports a determination. Prior-coaching win and round features mask truncated careers. The source-covered historical window for these accomplishments is 1985 onward.

The player inputs use reconciled D1 boxes under the strict game mask. PQ1 is 40 times points, rebounds, assists, steals and blocks minus missed field goals, missed free throws and turnovers, divided by minutes. PQ200 shrinks the per-40 rate toward the same-season national production mean with 200 prior minutes. Qualified rotation players clear 20% of the maximum possible individual minutes in eligible games, including overtime. Roster value shares use positive production above the national baseline weighted by minutes, with a null share when there is no positive denominator. Identity and prior-season eligibility are required for continuity. Starter status is required only for nonstarter production. These are box-production measures.

The six predeclared balanced ranking systems are COL, DOL, MOR, POM, SAG and WLK. Quality-cleared day-labelled releases at least four days before Selection Sunday are used in the primary research inputs, with at least three contributing systems per team. The available-system panel varies from 32 to 67 eligible codes by year. The seven-day guard leaves only two balanced systems in 2021 and therefore masks the balanced median that year. An additional median sensitivity uses only systems present in all earlier development seasons and available under the current guard, with no history in the first year. The three alternative median comparisons on the leading reference changed average loss by less than 0.001 nats relative to their matched four-day medians. A separate, explicitly post-screen test applied the same seven-day guard to the forward-leading balanced top-five share without changing the frozen inventory. Forward loss rose from 1.8523 to 1.9476, above the original reference at 1.9261. LOSO also rose from 1.9123 to 1.9261. The seven-day form covers 1,002 entrants and leaves all 68 entrants from 2021 in the forecast field with that feature missing. Archived day labels cannot establish exact publication times, and system continuity may conceal changes in calculation. All Massey screens are local academic research. Individual systems still need permission and dated availability clearance for deployment. [Feature dictionary](../results/phase5_integration_v1/feature_dictionary.csv) · [Coverage by season and family](../results/phase5_integration_v1/entrant_family_coverage.csv) · [All reason counts](../results/phase5_integration_v1/coverage_by_feature_and_reason.csv) · [Ranking guard audit](../results/phase5_integration_v1/massey_assumptions.csv) · [Post-screen ranking timing results](../results/phase5_integration_v1/massey_top_five_followup.csv)

![Availability of representative predictors by tournament season](../results/phase5_integration_v1/figures/entrant_coverage.png)

## Historical hypotheses

Each cell is **entrants / champions / Final Four teams**. These counts are descriptive. The conference opener comparison requires the earliest known played event before the forecast, with ties, unresolved ordering and unverified records kept out of the known cells. Administrative advances are tracked separately from wins. The 12 no-tournament entrant records and five verified administrative advances remain separate. Automatic bids require independent evidence.

| Condition | Yes | No | Unavailable |
| --- | ---: | ---: | ---: |
| At least ten completed D1 coaching years | 556 / 15 / 54 | 4 / 0 / 0 | 510 / 1 / 10 |
| First observed year at current program | 90 / 0 / 0 | 976 / 16 / 64 | 4 / 0 / 0 |
| First observed D1 career season | 38 / 0 / 0 | 1,032 / 16 / 64 | 0 / 0 / 0 |
| Independently confirmed first actual D1 career season | 0 / 0 / 0 | 1,032 / 16 / 64 | 38 / 0 / 0 |
| Any prior NCAA appearance | 857 / 15 / 61 | 213 / 1 / 3 | 0 / 0 / 0 |
| Any prior NCAA win | 679 / 15 / 60 | 389 / 1 / 4 | 2 / 0 / 0 |
| Any prior Final Four | 268 / 12 / 41 | 797 / 4 / 23 | 5 / 0 / 0 |
| Any prior NCAA championship | 128 / 8 / 25 | 909 / 8 / 37 | 33 / 0 / 2 |
| Lost the first played conference tournament game | 164 / 0 / 8 | 847 / 16 / 56 | 59 / 0 / 0 |
| Won the conference tournament | 274 / 1 / 14 | 481 / 8 / 26 | 315 / 7 / 24 |
| At least one played conference tournament win | 591 / 9 / 32 | 164 / 0 / 8 | 315 / 7 / 24 |
| At least three calendar days of conference rest | 349 / 0 / 14 | 406 / 9 / 26 | 315 / 7 / 24 |
| Rotation PQ200 above entrant-season median | 441 / 14 / 41 | 445 / 0 / 15 | 184 / 2 / 8 |
| Returning share above entrant-season median | 173 / 0 / 8 | 178 / 5 / 16 | 719 / 11 / 40 |
| Transfer share above entrant-season median | 31 / 1 / 2 | 320 / 4 / 22 | 719 / 11 / 40 |
| Balanced ordinal rank number above median, meaning worse | 530 / 0 / 5 | 540 / 16 / 59 | 0 / 0 / 0 |
| Balanced ordinal rank spread above median | 527 / 0 / 7 | 543 / 16 / 57 | 0 / 0 / 0 |
| Balanced recent ranking improvement above median | 487 / 2 / 17 | 515 / 13 / 43 | 68 / 1 / 4 |

The conference-title comparison has seven championship seasons with unresolved team-level title values. That makes the raw 1-of-9 comparison sensitive to coverage and late-game timing. The first-game result has complete championship coverage and eight Final Four teams lost their opener. All teams keep a probability and championship trends do not trigger elimination. [All 33 hypotheses and counts](../results/phase5_integration_v1/historical_hypothesis_counts.csv) · [Continuous summaries](../results/phase5_integration_v1/historical_hypothesis_distributions.csv)

## Benchmarks and frozen candidate design

The original modeling functions reproduced 336 archived outer-season results with **0.0 maximum log-loss discrepancy**. The replay includes tuned B12, P03, P05, P06, P03 raw trapezoid, its preseason-unranked top-two addition, P13/P15/P16 raw recent, AP-free P05 raw trapezoid, and both historical nested rules with and without AP. The independent Week 6 AP ranks and ranking status exactly match the prior model inputs on the development field. Historical conservative nested loss was 2.0789 LOSO and 2.0732 forward for the full pool, and 2.2479 LOSO and 2.1902 forward for the AP-free pool. B12 tuned loss was 2.4269 and 2.5280, respectively. [Benchmark reproduction](../results/phase5_integration_v1/benchmark_reproduction.csv)

After reproducing the references, 293 fixed specifications were frozen before attaching labels to the integrated table. They include 269 full-window specifications, 20 restricted Kill Shot specifications and four starter-window specifications. The predeclared nested pools contain 42 academic, 20 AP-free, 14 MacFax-only, 40 balanced-consensus and seven strict-snapshot specifications. Nested selection uses the declared compact family and combination lists. The larger single-variable screen is a separate analysis. The balanced-consensus pool permits non-ranking controls and excludes available-system terms. The AP-free pool can use third-party rankings and historical records. The MacFax-only pool excludes external polls, rankings and Kaggle-dependent coaching and conference features. Strict models use the strict research covariates and applicable strictly cut local player data.

All foldwise transformations were fitted on training rows only. Main new fixed runs use C = 0.3 and fold-local medians, with mean-imputation sensitivity. If a column is completely unavailable in training, the imputation default is zero and a constant training feature contributes no fitted signal. Nested selects specifications and C in {0.03, 0.3, 3.0} using four season-grouped inner folds for LOSO. Forward validation begins after eight training tournaments and uses the last three earlier inner seasons as validation, each with an expanding earlier training set. The restricted windows use four warm-up seasons. The minimum rule minimizes inner champion log loss. The conservative rule considers models within 0.05 nats, favoring fewer encoded predictors then smaller C. The shared solver applies ridge to binary champion logits and normalizes their sigmoid values over the complete held-out field. Multiclass Brier sums the squared probability errors over that field. Top-k and ranks use the existing tie convention. Paired 95% intervals resample entire development seasons 5,000 times. They describe the observed differences and do not account for the many specifications screened. [Frozen inventory and exact rules](../results/phase5_integration_v1/frozen_inventory.json)

## Fixed models, sensitivities and ablations

| Specification | LOSO loss | Forward loss | LOSO Brier | Forward Brier | LOSO top 1 / 5 / 10 | Forward top 1 / 5 / 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original Phase 5E reference | 1.8568 | 1.9261 | 0.7441 | 0.7823 | 6 / 14 / 15 | 2 / 7 / 7 |
| Add conference tournament champion | 1.8033 | 1.8800 | 0.7323 | 0.7735 | 7 / 14 / 15 | 3 / 7 / 8 |
| Add balanced-panel top-five share | 1.9123 | 1.8523 | 0.7380 | 0.7630 | 6 / 13 / 15 | 3 / 7 / 7 |
| Add productive rotation depth | 1.8473 | 1.8654 | 0.7165 | 0.7517 | 7 / 14 / 15 | 4 / 7 / 8 |
| Add compact conference family | 1.8238 | 1.9163 | 0.7457 | 0.7805 | 5 / 14 / 16 | 2 / 7 / 8 |
| AP-free P05 raw trapezoid | 2.0607 | 2.1566 | 0.7448 | 0.8016 | 7 / 14 / 14 | 2 / 7 / 7 |

Conference champion status improved 15/16 LOSO seasons, with mean paired change −0.0535 nats and interval [−0.1012, +0.0165], and improved 7/8 forward seasons. The fixed forward-leading balanced top-five share improved 6/8 forward seasons at −0.0738 [−0.1220, −0.0259]. The leading reference’s mean champion rank was 3.06 LOSO and 3.25 forward. Productive depth’s mean rank was 2.94 and 2.75, with a forward loss change of −0.0607 [−0.2071, +0.0786]. The coefficient signs were consistent in these fixed comparisons. Mean standardized LOSO coefficients were −0.378 for conference champion status, +0.297 for balanced top-five share, and +0.405 for productive depth, with corresponding forward means −0.402, +0.173 and +0.267. The conference coefficient measures the conditional association in the observed feature and can reflect which conference results clear the cutoff. It is neither a causal estimate nor an eligibility rule.

Among grouped additions to the leading reference, the conference family and ranking disagreement/movement improved mean loss in both modes. Adding balanced median, IQR and recent movement together produced 1.8390 LOSO and 1.9199 forward. The compact coaching, conference, player and ranking combination produced 1.9165 and 2.0279. Coaching, general PQ200, the independent AP additions, and both ranking-level families raised loss in both modes. The broad all-family stress model reached 2.0794 LOSO and 2.1823 forward. Dropping coaching tenure lowered its loss by 0.0501 and 0.1044. Dropping added AP features lowered it by 0.0543 and 0.0222. Dropping the conference family raised it by 0.0302 and 0.0283. The broader model remained behind the reference.

General player shrinkage at 100 and 400 minutes shifted the matched three-feature addition by less than 0.004 nats in both modes. The 95% quality gate lowered that addition’s loss by 0.0153 LOSO and 0.0524 forward. The 80% gate increased forward loss by 0.0828. These were prespecified robustness checks, with 90% and 200 minutes retained as research defaults. A separate true-nonstarter sensitivity uses eight seasons with at least 60% entrant bench coverage. The full family missingness-only control reached 3.3857 LOSO and 3.4785 forward versus uniform 4.2026 and 4.2195. Adding the same masks to the leading reference raised loss by 0.1252 and 0.2630. Local player masks alone were close to uniform. These are reasons to treat apparent improvements from record availability carefully. [Fixed leaderboard with rank and paired metrics](../results/phase5_integration_v1/fixed_leaderboard.csv) · [Ablations](../results/phase5_integration_v1/ablation_leaderboard.csv) · [Controls](../results/phase5_integration_v1/missingness_and_imputation.csv) · [Coefficient stability](../results/phase5_integration_v1/coefficient_stability.csv)

![Paired changes to the leading model by grouped predictor addition](../results/phase5_integration_v1/figures/grouped_feature_differences.png)

## Nested validation

| Pool | Minimum LOSO | Conservative LOSO | Minimum forward | Conservative forward |
| --- | ---: | ---: | ---: | ---: |
| Full academic | 2.0240 | 2.0062 | 2.0393 | 2.1754 |
| AP-free | 1.9892 | 1.9594 | 2.3946 | 2.4634 |
| MacFax-only | 2.1341 | 2.0423 | 2.3750 | 2.2806 |
| Balanced-consensus | 2.0137 | 1.9751 | 2.0393 | 2.1754 |
| Strict-snapshot | 2.2407 | 2.1689 | 2.2486 | 2.2486 |

The academic minimum strategy improved on the previous nested minimum strategy in both modes, yet lost to the original fixed reference by +0.1672 LOSO and +0.1131 forward. The academic conservative strategy was +0.1495 LOSO and +0.2492 forward against that same fixed reference, improving 10/16 and 2/8 seasons. Its paired intervals were [−0.1387, +0.5243] and [−0.0102, +0.5491]. The new AP-free conservative strategy improved over its fixed AP-free comparator in LOSO by 0.1013, then lost by 0.3068 forward. The strict selector improved relative to the strict core model, which is a different and narrower comparator. In the academic conservative runs, C = 3 occurred in 15/16 LOSO and 8/8 forward folds. Balanced rank level was selected in eight academic conservative LOSO folds. The forward conservative choices were dispersed across seven specifications. [Nested leaderboard and uncertainty](../results/phase5_integration_v1/nested_leaderboard.csv) · [All 240 outer-fold choices and penalties](../results/phase5_integration_v1/nested_fold_choices.csv) · [Season-by-season paired metrics](../results/phase5_integration_v1/season_paired_differences.csv)

## Kill Shot restricted experiment

The coverage rule selected 2014–2019 before attaching outcomes. It requires at least 20% of a tournament field to have a Kill Shot rate meeting all three 90% gates for valid games, validated possessions and possession-input coverage. No development season had 90% national coverage. Full seasonal fields were retained, with Kill Shot predictors null for unqualified teams and imputed within the fold. The eligible window has 408 entrants, of whom 212 have observed primary rates. The main metric retains maximal uninterrupted runs across period boundaries. No opponent adjustment or additional download was performed.

On the leading baseline, adding scoring coverage indicators alone reduced restricted loss by 0.1172 LOSO and 0.1350 forward. Adding qualified Kill Shot margin to that coverage-adjusted baseline reduced it another 0.0201 LOSO and 0.0066 forward. On the P05 variant the incremental change was +0.0247 LOSO and −0.0030 forward. The forward comparison has only two seasons. These inconsistent increments and the strong coverage-only effect support keeping scoring in its separate exploratory pool. With the leading baseline and coverage terms held fixed, the 80% sensitivity was −0.0242 LOSO and −0.0180 forward. The 95% sensitivity was +0.0307 and +0.1242. These are reported against the matching coverage-only reference. [Restricted results](../results/phase5_integration_v1/restricted_window_results.csv)

## Strict cutoff comparison

A uses the original stored MacFax ratings. B uses the legacy-date replay of the research ratings. C uses the same research procedure and the strict game mask. The comparable models use one shared D1 raw-stat definition across the three lanes. The original Phase 5E reference remains a separately reproduced baseline with its original stored shooting and full historic inputs. A reproduced the archived trapezoid, game underperformance and recent-form values before B and C were compared. Ratings and applicable four factors, WAB, SOS and D1 games are loaded from their corresponding pinned lane. D1 shooting totals, game residuals, recent form, national z-scores and trapezoid geometry use that lane’s own ratings or game population as applicable. The B and C conference audit uses a consistent event reconciliation, mask, team-side scores and in-lane opponent strength. Published seed is common and forecast-known. The compared models use common predictors where parity was independently verified. Full original-specification reconstruction with strictly eligible analogues for every legacy scope was outside the validated parity, so the paired comparison uses narrower AP-free specifications.

The legacy date lane has 81,926 games and the strict lane has 81,746. The historical date audit identified 181 games dated on Selection Sunday. Six passed the documented pre-announcement final-availability check and 175 were withheld as unresolved. Five independently verified noncompetitive finals were excluded separately. Prior-date games follow the expansion’s documented prior-date presumption with authoritative exceptions. The conservative announcement proxy and differences in game-final availability limit the comparison. Across 1,070 entrants, B to C changes AdjEM by 0.102 points per 100 possessions in absolute mean and flips nine trapezoid flags.

| Same predictor specification across snapshots | A LOSO / forward | B LOSO / forward | C LOSO / forward |
| --- | --- | --- | --- |
| Core | 2.3028 / 2.4635 | 2.3050 / 2.4667 | 2.3121 / 2.4629 |
| Trapezoid | 2.0546 / 2.1525 | 2.0162 / 2.1038 | 2.1169 / 2.1963 |
| Recent form | 2.0861 / 2.2032 | 2.0851 / 2.2006 | 2.1467 / 2.2637 |

For the trapezoid specification, A to B lowered mean loss by 0.0383 LOSO and 0.0488 forward. B to C raised it by 0.1006 and 0.0925. The latter comparison isolates game eligibility under the research methodology. Higher retrospective loss under a conservative cutoff gives no grounds to move the forecast instant. [Snapshot field parity and differences](../results/phase5_integration_v1/snapshot_feature_differences.csv) · [Matched model comparisons](../results/phase5_integration_v1/snapshot_comparison.csv) · [Cutoff evidence](../reports/phase5_acquisition_expansion_v1.md)

![Paired changes from rating methodology and cutoff](../results/phase5_integration_v1/figures/snapshot_pairing.png)

## Reproduction and release boundaries

Run from the regression repository root after making the unchanged local expansion release available. These scripts read local files. The validation manifest includes SHA-256 checksums for the Phase 5F scripts, reports and generated artifacts.

```bash
p=crystal_ball/scripts/phase5_integration_v1
.venv/bin/python -B "$p/benchmarks.py"
.venv/bin/python -B "$p/snapshots.py"
.venv/bin/python -B "$p/supplements.py"
.venv/bin/python -B "$p/integrate.py"
.venv/bin/python -B "$p/inventory.py"
.venv/bin/python -B "$p/evaluate.py"
.venv/bin/python -B "$p/massey_top_five_followup.py"
.venv/bin/python -B "$p/hypotheses.py"
.venv/bin/python -B "$p/plots.py"
.venv/bin/python -B -m unittest discover -s crystal_ball/tests/phase5_integration_v1 -v
.venv/bin/python -B "$p/verify.py"
```

The new predictor, masks/provenance, separate labels and fold-level team details are under the ignored `data/raw/phase5_integration_v1/` relative to Crystal Ball. Public-facing series of ranks, raw ranking extracts, game rows, and entrant-level source derivatives stay local. Treat the aggregate CSVs and this full report as local research materials. The companion aggregate report uses only existing MacFax-dependent modeling and user-owned box construction, with neither dataset extracts nor third-party model results. The Kaggle license and competition conditions still apply to original and derived source materials, and rank-system-specific redistribution is unresolved. [Official Kaggle terms](https://www.kaggle.com/competitions/march-machine-learning-mania-2026/rules) · [NCAA site terms](https://www.ncaa.org/terms-of-service/) · [Sports Reference data usage](https://www.sports-reference.com/data_use.html) · [Companion aggregate report](phase5_integration_v1_shareable.md)

The timed processing stages used about two minutes on CPU, with evaluation peaking at about 441 MiB RSS. The first exploratory timing run omitted the reference’s implicit AP rank-status term and stopped before scoring. The rerun included it and exactly reproduced the four-day comparator. The immutable writer also rejected a stale provisional manifest after the Git status paragraph changed. The provisional copy was archived privately and the final manifest regenerated. The private output and plotting cache occupied approximately 19 MiB, and aggregate CSVs and figures approximately 3.5 MiB. Nine Phase 5F tests and 21 existing acquisition and expansion tests passed. All 6,904 frozen-inventory outer model/season probability checks and 72 exploratory timing checks had a 65- or 68-team field and probabilities summing to one within the 10⁻¹² validation tolerance. Regression Git ignore rules were confirmed for the user-supplied Kaggle material, integrated predictors and labels. [Integrity and resources manifest](../results/phase5_integration_v1/phase5f_manifest.json)

Regression remained on `crystal-ball-v4` at `6d656c62f770a56a6bb703f42fb60eed4522a18e` throughout. Existing work is preserved, and the only new research outputs are Phase 5F paths. MacFax started on `main` at `4bbd5f2e66342031c0b2b005e175096105542bfa`. During implementation the reflog recorded a separate checkout and commit on `fix/ncaa-team-alias-ingest`, followed by a checkout back to `main`. The final MacFax status was `main` at `4f8dbdcc386b2729f7f59c6e625f74395e74cc0d` with the same four working-tree edits. The four pre-existing MacFax edits were preserved with the same binary diff SHA-256 `6d5bd4976c41e1eeed5003a097629499f85a8ff1a619a4c4f9b43ad975137619`. Phase 5F made no MacFax writes, database connections, or service, configuration or container changes. Nothing was committed or pushed in this work. Bracket-path modeling, the next regularization phase, external scoring acquisition and deployment remain outside this release.
