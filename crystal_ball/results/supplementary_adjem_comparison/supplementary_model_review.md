# NCAA Crystal Ball · Friday supplementary model review

**Keep the frozen A_primary as the presentation’s academic primary, use CB12 for the PCA result, and show CB20 as the development-selected challenger.** Direct AdjEM alone did not improve the strongest PCA championship regression. Putting AdjEM inside PCA (CB16) increased calibrated forward loss from 1.849165 to 1.883015. Protecting it outside PCA (CB17) also increased loss, to 1.868647. Both had worse full LOSO loss than CB12. Adding WAB with AdjEM produced a forward gain of 0.0226 versus CB12, below the 0.05 screen.

Roster depth changed the comparison. CB19 and CB20 cleared 0.05 against CB12 in calibrated forward validation. CB20, which protects AdjEM and roster depth outside PCA, led at 1.742034, a gain of 0.107131 versus CB12 and 0.005693 versus CB14. The latter gain falls below the practical screen and favors CB20 in only three of eight seasons. Raw forward probabilities actually favored CB14 by 0.011283. CB20's raw gain over CB12 was just 0.004912. The calibrated forward result depends on temperature selection, and the combined specification cannot isolate a benefit from AdjEM.

CB12 retained the lowest calibrated LOSO loss (1.739945). CB20 scored 1.834439, 0.094493 worse than CB12 and 0.074346 better than CB14. Every non-seed model captured 14/16 LOSO champions and 7/8 forward champions in its top five. In forward validation CB20 identified the champion first once, CB14 twice, and CB19 three times. CB14 also had a lower forward Brier score than CB20 (0.7527 versus 0.7594). These results support preserving the existing presentation hierarchy.

The **frozen A_primary** combines a calibrated matchup model with CB14 championship probabilities using a training-selected reconciliation weight. Its archived full-window championship losses were 1.805724 forward and 1.893859 LOSO. The control values of 1.747726 and 1.908785 refer specifically to standalone calibrated CB14. The supplementary experiment compares standalone championship regressions. It supplies no new blended or independent test result.

## Scope and verification

The corrected Phase 14R development snapshot contains 1,070 entrants and one observed champion in each of 16 tournaments from 2005 through 2021, excluding 2020. The expanding window predicts 2013–2019 and 2021 using only earlier seasons. The other validation holds out each tournament in turn. Both weight tournaments equally. All results below concern the standalone championship regressions unless labeled as the frozen bracket primary.

The corrected development table, bracket sidecar, labels, bracket code and source manifests passed the archived integrity checks. Refits of CB12, CB14 and Seed matched the original outer-fold choices for C, component count and temperature in all 24 folds per model. Every raw and calibrated entrant probability agreed to absolute tolerance 1e−10. Loss, Brier, rank and top-five capture agreed in every season to 1e−9. The two calibrated anchor pairs reproduced at six decimals. The comparison used cached reconstructed predictors, development graphs and within-run fold computations. It used development outcomes only.

The existing championship specifications and earlier path, ridge, PCA and interaction inventories were checked before fitting. CB16–CB21 were available and specify six distinct regressions. The corrected finalists use continuous AdjEM in several other predictor pools. CB12 already carries efficiency information indirectly through its trapezoid and bracket-path predictors.

## Predictor specifications

H contains `log_seed`, `ap_poll_week6`, `ap_ranked`, `ft_pct`, `raw_under10`, `inside_trapezoid`, `pre_unranked_top2`, `d_em_region_elite` and `x_em_burden`. The region count measures other top-ten AdjEM entrants in the team's region. Path burden is the mean expected opponent AdjEM across the six main-bracket rounds, using announced topology and a matchup slope estimated from eligible training seasons. Continuous `adj_em` is adjusted offensive efficiency minus adjusted defensive efficiency in points per 100 possessions. `wab_z` is standardized wins above bubble. `pq_depth` measures the effective number of above-baseline rotation contributors.

| Model | Championship design before ridge logistic regression |
|---|---|
| Seed | Standardized log seed |
| CB12 | PCA on H |
| CB14 | H plus roster depth and a standardized depth × learned path-burden product |
| CB16 | PCA on H and AdjEM |
| CB17 | PCA on H, with AdjEM retained as its own coefficient |
| CB18 | PCA on H, AdjEM and WAB |
| CB19 | PCA on H, AdjEM and roster depth |
| CB20 | PCA on H, with AdjEM and roster depth retained as their own coefficients |
| CB21 | Standardized H and AdjEM, directly fitted |

## Validation and scoring

The run reused the Phase 14R championship design, ridge objective, fold builder, calibration and bracket feature functions. Within each fit the training rows supply medians, means, population scales and unwhitened PCA axes. Protected columns are standardized and penalized alongside retained PCs. Ridge uses an unpenalized intercept and a squared-slope penalty of 1/(2C). The C menu was 0.003, 0.01, 0.03, 0.1, 0.3, 1, 3, 10 and 30. Eligible PCA counts are 1, 2, 3, 4, 5, 6, 8 and 10, strictly below the size of the PCA block. The minimum mean inner championship loss selects the configuration, with ties resolved by smaller design dimension and then smaller C. The original fallback for fewer than five training seasons uses C = 0.3 and three components for PCA.

LOSO tuning uses four season-grouped inner folds. Forward tuning uses the last three eligible training seasons as one-season-ahead assessments. Calibration makes fresh inner out-of-fold predictions with tuning repeated inside each calibration training split. It minimizes championship log loss over temperatures 0.65, 0.8, 0.9, 1, 1.1, 1.25, 1.5 and 2. Each learned path calculation excludes its own season and is restricted to its fit's training pool. Chronological calculations use only earlier seasons and the archived fixed-slope fallback when history is short.

For each field, raw championship probability is the entrant's fitted logistic score divided by the sum of all entrant scores. Calibration raises each field probability to the power 1/T and renormalizes. Championship log loss is −ln(probability of the observed champion). The categorical Brier score sums squared probability errors over the field. Smaller values favor both scores and rank. Ties receive midranks and fractional credit at top-k cutoffs, which matters for the seed benchmark. Positive gains in the tables indicate lower loss than the reference. Percentage gains use the matching seed-only loss as denominator.

## Complete leaderboard and champion identification

### Forward · 8 tournaments · calibrated

| Model | Log loss | Brier | capture 1 / 3 / 5 / 10 (%) | Mean rank | Median rank | Gain vs seed | Gain (%) |
|---|---|---|---|---|---|---|---|
| CB20 | 1.7420 | 0.7594 | 12.5 / 75 / 87.5 / 100 | 2.8750 | 2.5000 | 0.8575 | 32.9868 |
| CB14 | 1.7477 | 0.7527 | 25 / 75 / 87.5 / 100 | 2.8750 | 2.0000 | 0.8518 | 32.7678 |
| CB19 | 1.7631 | 0.7565 | 37.5 / 75 / 87.5 / 100 | 2.6250 | 2.5000 | 0.8364 | 32.1753 |
| CB18 | 1.8266 | 0.8037 | 25 / 75 / 87.5 / 100 | 2.8750 | 3.0000 | 0.7729 | 29.7337 |
| CB12 | 1.8492 | 0.7990 | 25 / 75 / 87.5 / 100 | 3.0000 | 3.0000 | 0.7504 | 28.8656 |
| CB17 | 1.8686 | 0.8082 | 12.5 / 75 / 87.5 / 100 | 3.0000 | 3.0000 | 0.7309 | 28.1162 |
| CB16 | 1.8830 | 0.8068 | 25 / 75 / 87.5 / 100 | 2.8750 | 3.0000 | 0.7165 | 27.5635 |
| CB21 | 1.9692 | 0.8136 | 25 / 75 / 87.5 / 100 | 3.2500 | 3.0000 | 0.6303 | 24.2473 |
| Seed | 2.5995 | 0.8661 | 18.75 / 56.25 / 78.125 / 87.5 | 6.0000 | 2.5000 | 0.0000 | 0.0000 |

Top five by championship log loss, in order — CB20 (1.7420), CB14 (1.7477), CB19 (1.7631), CB18 (1.8266), CB12 (1.8492).

### Forward · 8 tournaments · raw

| Model | Log loss | Brier | capture 1 / 3 / 5 / 10 (%) | Mean rank | Median rank | Gain vs seed | Gain (%) |
|---|---|---|---|---|---|---|---|
| CB18 | 1.8272 | 0.8031 | 25 / 75 / 87.5 / 100 | 2.8750 | 3.0000 | 0.7782 | 29.8693 |
| CB19 | 1.8282 | 0.7775 | 37.5 / 75 / 87.5 / 100 | 2.6250 | 2.5000 | 0.7772 | 29.8313 |
| CB14 | 1.8339 | 0.7750 | 25 / 75 / 87.5 / 100 | 2.8750 | 2.0000 | 0.7716 | 29.6134 |
| CB20 | 1.8452 | 0.7936 | 12.5 / 75 / 87.5 / 100 | 2.8750 | 2.5000 | 0.7603 | 29.1804 |
| CB12 | 1.8501 | 0.8046 | 25 / 75 / 87.5 / 100 | 3.0000 | 3.0000 | 0.7554 | 28.9919 |
| CB16 | 1.8816 | 0.8104 | 25 / 75 / 87.5 / 100 | 2.8750 | 3.0000 | 0.7238 | 27.7813 |
| CB17 | 1.8958 | 0.8142 | 12.5 / 75 / 87.5 / 100 | 3.0000 | 3.0000 | 0.7097 | 27.2381 |
| CB21 | 1.9915 | 0.8175 | 25 / 75 / 87.5 / 100 | 3.2500 | 3.0000 | 0.6140 | 23.5648 |
| Seed | 2.6054 | 0.8670 | 18.75 / 56.25 / 78.125 / 87.5 | 6.0000 | 2.5000 | 0.0000 | 0.0000 |

Top five by championship log loss, in order — CB18 (1.8272), CB19 (1.8282), CB14 (1.8339), CB20 (1.8452), CB12 (1.8501).

### LOSO · 16 tournaments · calibrated

| Model | Log loss | Brier | capture 1 / 3 / 5 / 10 (%) | Mean rank | Median rank | Gain vs seed | Gain (%) |
|---|---|---|---|---|---|---|---|
| CB12 | 1.7399 | 0.7180 | 43.75 / 81.25 / 87.5 / 100 | 2.5625 | 2.0000 | 0.7125 | 29.0512 |
| CB16 | 1.7757 | 0.7194 | 31.25 / 75 / 87.5 / 100 | 2.8125 | 2.0000 | 0.6767 | 27.5950 |
| CB17 | 1.7914 | 0.7307 | 31.25 / 75 / 87.5 / 100 | 2.8125 | 2.0000 | 0.6610 | 26.9536 |
| CB19 | 1.8340 | 0.7124 | 37.5 / 81.25 / 87.5 / 93.75 | 3.1250 | 2.0000 | 0.6184 | 25.2172 |
| CB20 | 1.8344 | 0.7171 | 43.75 / 81.25 / 87.5 / 93.75 | 2.8750 | 2.0000 | 0.6180 | 25.1981 |
| CB18 | 1.8375 | 0.7404 | 31.25 / 75 / 87.5 / 100 | 2.9375 | 2.0000 | 0.6149 | 25.0733 |
| CB14 | 1.9088 | 0.7325 | 43.75 / 81.25 / 87.5 / 87.5 | 3.0625 | 2.0000 | 0.5436 | 22.1665 |
| CB21 | 1.9549 | 0.7495 | 31.25 / 75 / 87.5 / 87.5 | 3.2500 | 2.0000 | 0.4975 | 20.2860 |
| Seed | 2.4524 | 0.8607 | 18.75 / 56.25 / 76.5625 / 87.5 | 5.2500 | 2.5000 | 0.0000 | 0.0000 |

Top five by championship log loss, in order — CB12 (1.7399), CB16 (1.7757), CB17 (1.7914), CB19 (1.8340), CB20 (1.8344).

### LOSO · 16 tournaments · raw

| Model | Log loss | Brier | capture 1 / 3 / 5 / 10 (%) | Mean rank | Median rank | Gain vs seed | Gain (%) |
|---|---|---|---|---|---|---|---|
| CB12 | 1.8043 | 0.7374 | 43.75 / 81.25 / 87.5 / 100 | 2.5625 | 2.0000 | 0.6701 | 27.0824 |
| CB16 | 1.8363 | 0.7372 | 31.25 / 75 / 87.5 / 100 | 2.8125 | 2.0000 | 0.6381 | 25.7889 |
| CB17 | 1.8466 | 0.7464 | 31.25 / 75 / 87.5 / 100 | 2.8125 | 2.0000 | 0.6279 | 25.3733 |
| CB20 | 1.8468 | 0.7230 | 43.75 / 81.25 / 87.5 / 93.75 | 2.8750 | 2.0000 | 0.6277 | 25.3668 |
| CB18 | 1.8519 | 0.7476 | 31.25 / 75 / 87.5 / 100 | 2.9375 | 2.0000 | 0.6226 | 25.1602 |
| CB19 | 1.8754 | 0.7193 | 37.5 / 81.25 / 87.5 / 93.75 | 3.1250 | 2.0000 | 0.5990 | 24.2092 |
| CB14 | 1.8769 | 0.7251 | 43.75 / 81.25 / 87.5 / 87.5 | 3.0625 | 2.0000 | 0.5976 | 24.1497 |
| CB21 | 1.9443 | 0.7563 | 31.25 / 75 / 87.5 / 87.5 | 3.2500 | 2.0000 | 0.5302 | 21.4260 |
| Seed | 2.4745 | 0.8629 | 18.75 / 56.25 / 76.5625 / 87.5 | 5.2500 | 2.5000 | 0.0000 | 0.0000 |

Top five by championship log loss, in order — CB12 (1.8043), CB16 (1.8363), CB17 (1.8466), CB20 (1.8468), CB18 (1.8519).

## Paired season sensitivity

Each gain equals control loss minus candidate loss on the same seasons and probability variant. The 0.05 screen applies to the mean. Intervals below resample paired seasons 5,000 times (seed 56013) and show the 2.5th and 97.5th percentiles. Drop-one ranges omit each scored tournament in turn without retuning. With eight forward outcomes, overlapping training histories and six exploratory candidates, these summaries describe sensitivity. They do not establish statistical significance.

### FORWARD · calibrated gains

| model | control | log_loss_gain | seasons_improved | bootstrap_low | bootstrap_high | drop_one_min | drop_one_max |
|---|---|---|---|---|---|---|---|
| CB16 | CB12 | -0.0338 | 3 | -0.1315 | 0.0645 | -0.0658 | -0.0037 |
| CB16 | CB14 | -0.1353 | 2 | -0.3760 | 0.1378 | -0.2362 | -0.0601 |
| CB17 | CB12 | -0.0195 | 3 | -0.1595 | 0.1165 | -0.0666 | 0.0356 |
| CB17 | CB14 | -0.1209 | 4 | -0.3968 | 0.1608 | -0.2104 | -0.0195 |
| CB18 | CB12 | 0.0226 | 4 | -0.0706 | 0.1160 | -0.0095 | 0.0512 |
| CB18 | CB14 | -0.0789 | 4 | -0.3236 | 0.1898 | -0.1754 | -0.0032 |
| CB19 | CB12 | 0.0860 | 4 | -0.1704 | 0.3430 | 0.0101 | 0.1562 |
| CB19 | CB14 | -0.0154 | 4 | -0.1843 | 0.1483 | -0.0587 | 0.0483 |
| CB20 | CB12 | 0.1071 | 4 | -0.1217 | 0.3429 | 0.0395 | 0.1672 |
| CB20 | CB14 | 0.0057 | 3 | -0.1562 | 0.1821 | -0.0456 | 0.0530 |
| CB21 | CB12 | -0.1201 | 4 | -0.3198 | 0.0515 | -0.1795 | -0.0457 |
| CB21 | CB14 | -0.2215 | 2 | -0.4281 | -0.0226 | -0.2805 | -0.1452 |

### LOSO · calibrated gains

| model | control | log_loss_gain | seasons_improved | bootstrap_low | bootstrap_high | drop_one_min | drop_one_max |
|---|---|---|---|---|---|---|---|
| CB16 | CB12 | -0.0357 | 6 | -0.0931 | 0.0209 | -0.0494 | -0.0226 |
| CB16 | CB14 | 0.1331 | 8 | -0.1002 | 0.4042 | 0.0619 | 0.1744 |
| CB17 | CB12 | -0.0514 | 5 | -0.0975 | -0.0076 | -0.0614 | -0.0376 |
| CB17 | CB14 | 0.1174 | 8 | -0.1383 | 0.4131 | 0.0399 | 0.1626 |
| CB18 | CB12 | -0.0976 | 6 | -0.2390 | -0.0039 | -0.1137 | -0.0399 |
| CB18 | CB14 | 0.0713 | 9 | -0.1621 | 0.3507 | -0.0077 | 0.1103 |
| CB19 | CB12 | -0.0940 | 8 | -0.3376 | 0.1053 | -0.1318 | -0.0162 |
| CB19 | CB14 | 0.0748 | 9 | -0.0407 | 0.2141 | 0.0275 | 0.0972 |
| CB20 | CB12 | -0.0945 | 8 | -0.3322 | 0.1011 | -0.1297 | -0.0347 |
| CB20 | CB14 | 0.0743 | 9 | -0.0056 | 0.1648 | 0.0507 | 0.0906 |
| CB21 | CB12 | -0.2150 | 4 | -0.3897 | -0.0706 | -0.2408 | -0.1627 |
| CB21 | CB14 | -0.0461 | 7 | -0.2533 | 0.1946 | -0.1337 | -0.0009 |

### CB20 in each forward tournament

| season | Gain vs CB12 | Gain vs CB14 |
|---|---|---|
| 2013 | 0.5026 | 0.3646 |
| 2014 | -0.3134 | 0.3547 |
| 2015 | -0.2433 | -0.0259 |
| 2016 | -0.1469 | -0.0876 |
| 2017 | 0.0201 | -0.2333 |
| 2018 | -0.0263 | 0.1339 |
| 2019 | 0.5802 | -0.1353 |
| 2021 | 0.4839 | -0.3256 |

The largest gains against CB12 occurred in 2019 (+0.5802), 2013 (+0.5026) and 2021 (+0.4839). Against CB14, 2013 and 2014 favored CB20, while 2017 and 2021 favored CB14. Dropping one forward season moved the CB20 gain versus CB14 from −0.0456 to +0.0530. The paired bootstrap interval was −0.1562 to +0.1821.

## Champion ranks by year

Temperature scaling preserved entrant order across the scored fields. Each row below therefore applies to both probability variants. The seasonal CSV gives the actual champion probability, log loss, Brier score, rank and capture credit for each variant.

### FORWARD

| season | champion | Seed | CB12 | CB14 | CB16 | CB17 | CB18 | CB19 | CB20 | CB21 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2013 | Louisville | 2.5 | 1.0 | 2.0 | 1.0 | 2.0 | 1.0 | 1.0 | 2.0 | 1.0 |
| 2014 | Connecticut | 26.5 | 6.0 | 9.0 | 6.0 | 6.0 | 6.0 | 6.0 | 6.0 | 9.0 |
| 2015 | Duke | 2.5 | 3.0 | 4.0 | 4.0 | 4.0 | 4.0 | 4.0 | 4.0 | 4.0 |
| 2016 | Villanova | 6.5 | 3.0 | 2.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| 2017 | North Carolina | 2.5 | 3.0 | 2.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| 2018 | Villanova | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2019 | Virginia | 2.5 | 4.0 | 2.0 | 3.0 | 2.0 | 3.0 | 2.0 | 2.0 | 3.0 |
| 2021 | Baylor | 2.5 | 3.0 | 1.0 | 2.0 | 3.0 | 2.0 | 1.0 | 2.0 | 2.0 |

### LOSO

| season | champion | Seed | CB12 | CB14 | CB16 | CB17 | CB18 | CB19 | CB20 | CB21 |
|---|---|---|---|---|---|---|---|---|---|---|
| 2005 | North Carolina | 2.5 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| 2006 | Florida | 10.5 | 4.0 | 5.0 | 4.0 | 4.0 | 4.0 | 5.0 | 5.0 | 5.0 |
| 2007 | Florida | 2.5 | 1.0 | 3.0 | 2.0 | 2.0 | 2.0 | 3.0 | 2.0 | 2.0 |
| 2008 | Kansas | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2009 | North Carolina | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2010 | Duke | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2011 | Connecticut | 10.5 | 7.0 | 11.0 | 8.0 | 8.0 | 10.0 | 12.0 | 11.0 | 11.0 |
| 2012 | Kentucky | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2013 | Louisville | 2.5 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| 2014 | Connecticut | 26.5 | 8.0 | 11.0 | 8.0 | 8.0 | 8.0 | 10.0 | 9.0 | 11.0 |
| 2015 | Duke | 2.5 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| 2016 | Villanova | 6.5 | 3.0 | 3.0 | 4.0 | 4.0 | 4.0 | 3.0 | 3.0 | 4.0 |
| 2017 | North Carolina | 2.5 | 2.0 | 1.0 | 2.0 | 2.0 | 2.0 | 2.0 | 1.0 | 2.0 |
| 2018 | Villanova | 2.5 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| 2019 | Virginia | 2.5 | 3.0 | 2.0 | 3.0 | 3.0 | 3.0 | 2.0 | 2.0 | 3.0 |
| 2021 | Baylor | 2.5 | 1.0 | 1.0 | 2.0 | 2.0 | 2.0 | 1.0 | 1.0 | 2.0 |

## Fitted parameters and interpretation

### Frozen academic primary and its CB14 championship component

The 16-season chronological refit selected a championship reconciliation weight of 1.0. At this weight A_primary's championship distribution equals calibrated CB14. Its base game model continues to supply the tournament path distribution used in reconciliation. The stored fit uses ridge C = 0.03 and game-logit temperature 1.25 on opponent differences in standardized AdjEM, log seed, free-throw percentage, large negative residual share, trapezoid membership, WAB z-score, schedule rank, games played, adjusted defensive rebounding, offensive rebounding, opponent turnovers, recent form, and rotation, supporting cast, depth, dispersion and retained roster production. The archived outer folds selected their own weights.

CB14 takes H plus standardized depth. It adds the product of standardized depth and standardized learned path burden, then centers that product at −0.182667 and scales it by 1.038615. Its chronological refit used C = 0.3, zero PCs, T = 0.65 and intercept −6.739922. The interaction coefficient is −0.285116. At mean burden, one SD more depth changes the pre-normalization log odds by +0.045433. At burden one SD above average, the corresponding change is approximately −0.2291 (0.045433 − 0.285116/1.038615). This describes a fitted conditional association. Seed, polls, efficiency-based path difficulty and roster metrics overlap in the information they carry.

| Predictor | Impute | Center | Scale | Logit coefficient | Odds multiplier per SD |
|---|---|---|---|---|---|
| log_seed | 2.197225 | 1.947396 | 0.761997 | -0.459267 | 0.631747 |
| ap_poll_week6 | 26.000000 | 21.472897 | 7.633345 | -0.653414 | 0.520266 |
| ap_ranked | 0.000000 | 0.335514 | 0.472170 | 0.334090 | 1.396668 |
| ft_pct | 0.708368 | 0.708686 | 0.033781 | 0.609383 | 1.839297 |
| raw_under10 | 0.218750 | 0.222779 | 0.053784 | 0.508198 | 1.662293 |
| inside_trapezoid | 0.000000 | 0.110280 | 0.313239 | 0.532212 | 1.702695 |
| pre_unranked_top2 | 0.000000 | 0.012150 | 0.109553 | -0.135224 | 0.873521 |
| d_em_region_elite | 2.000000 | 2.355140 | 0.724115 | 0.101901 | 1.107274 |
| x_em_burden | 21.917456 | 21.646824 | 2.102977 | -0.255428 | 0.774585 |
| pq_depth | 3.175536 | 3.239979 | 0.935768 | 0.045433 | 1.046481 |

### CB12 as the PCA reference

The chronological development refit used five unwhitened PCs on H, ridge C = 30 and T = 0.65. Its intercept was −8.863557 and the PC coefficients, in the archived axis orientation, were −1.385301, −0.083681, −0.887787, +0.372175 and +1.301238. The table projects these slopes back onto the standardized H predictors. No separate continuous AdjEM term enters this regression.

| Predictor | Impute | Center | Scale | Logit coefficient | Odds multiplier per SD |
|---|---|---|---|---|---|
| log_seed | 2.197225 | 1.947396 | 0.761997 | -0.640941 | 0.526796 |
| ap_poll_week6 | 26.000000 | 21.472897 | 7.633345 | -1.027836 | 0.357780 |
| ap_ranked | 0.000000 | 0.335514 | 0.472170 | 1.012193 | 2.751628 |
| ft_pct | 0.708368 | 0.708686 | 0.033781 | 0.772757 | 2.165729 |
| raw_under10 | 0.218750 | 0.222779 | 0.053784 | 0.820681 | 2.272047 |
| inside_trapezoid | 0.000000 | 0.110280 | 0.313239 | 0.664318 | 1.943164 |
| pre_unranked_top2 | 0.000000 | 0.012150 | 0.109553 | -0.263295 | 0.768515 |
| d_em_region_elite | 2.000000 | 2.355140 | 0.724115 | 0.315909 | 1.371506 |
| x_em_burden | 21.917456 | 21.646824 | 2.102977 | -0.416008 | 0.659675 |

### CB20 as the exploratory candidate

CB20 takes five unwhitened PCs of H plus separate standardized AdjEM and roster-depth columns in the full-development chronological fit. It uses ridge C = 10 and T = 0.65. Its intercept was −8.754801. In order, its five PC slopes were −1.323859, −0.064869, −0.947023, +0.407685 and +1.212307. Its two protected slopes were −0.154701 for AdjEM and +0.501994 for roster depth. Holding the other model coordinates fixed, an 8.431-point increase in AdjEM multiplies the fitted binary odds by 0.857. A 0.936-unit increase in depth multiplies them by 1.652. Several H inputs already incorporate efficiency. The negative partial AdjEM coefficient therefore does not establish that improving a team’s efficiency reduces its championship prospects.

| Predictor | Impute | Center | Scale | Logit coefficient | Odds multiplier per SD |
|---|---|---|---|---|---|
| log_seed | 2.197225 | 1.947396 | 0.761997 | -0.606895 | 0.545040 |
| ap_poll_week6 | 26.000000 | 21.472897 | 7.633345 | -0.976301 | 0.376702 |
| ap_ranked | 0.000000 | 0.335514 | 0.472170 | 0.953456 | 2.594660 |
| ft_pct | 0.708368 | 0.708686 | 0.033781 | 0.824690 | 2.281174 |
| raw_under10 | 0.218750 | 0.222779 | 0.053784 | 0.784923 | 2.192238 |
| inside_trapezoid | 0.000000 | 0.110280 | 0.313239 | 0.653331 | 1.921931 |
| pre_unranked_top2 | 0.000000 | 0.012150 | 0.109553 | -0.320310 | 0.725924 |
| d_em_region_elite | 2.000000 | 2.355140 | 0.724115 | 0.272240 | 1.312902 |
| x_em_burden | 21.917456 | 21.646824 | 2.102977 | -0.399026 | 0.670973 |
| adj_em | 15.130727 | 14.292477 | 8.430776 | -0.154701 | 0.856672 |
| pq_depth | 3.175536 | 3.239979 | 0.935768 | 0.501994 | 1.652013 |

Tables use population standard deviations after training-median imputation. The slopes apply to standardized predictors on the binary-logit scale, before normalizing across entrants and temperature scaling. For the PCA models the back-projected slopes produce the same linear score as the retained components, up to the numerically negligible PCA centering offset. A one-SD conditional change is illustrative for a binary predictor. Its actual zero-to-one change is the coefficient divided by its scale. For CB14 the separate interaction modifies the depth and burden slopes. Given any field and fitted linear scores η, the calibrated title probability for entrant i is sigmoid(ηᵢ)^(1/T) divided by the sum of those powered scores over all entrants. Absolute championship probabilities therefore depend on the other teams in the bracket.

## Reproduction and files

The source of record for training and scoring is `crystal_ball/data/raw/phase14_revalidation_v1/crystal_ball_corrected_revalidation.qmd` (SHA-256 `0f389718bc75f4eaadde45b89889f3d51b2abd947aba1d6f388232be31a3cfc6`). The corrected development table SHA-256 is `6ef333a31969feb39d7faeda9dd26ad88029dc7486d9969c36ee4d66d16defa3`. The full-development refit uses `fit_champ_artifact` from the corrected freeze with the same chronological tuning and calibration. The frozen protocol SHA-256 is `8672348d633cc3026b91e516e33d55b8ba42855596e5c07dc0dc48ff18684d84`. Six historical development brackets have retrospective topology, and the corrected cutoff reconstruction relies on retrospectively maintained records. Performance here is development evidence.

[Complete model comparison](model_comparison.csv) · [Champion probabilities and ranks](champion_rankings_by_season.csv) · [Season-level paired differences and summaries](paired_model_comparisons.csv) · [Fold selections and development refits](selected_hyperparameters.csv)
