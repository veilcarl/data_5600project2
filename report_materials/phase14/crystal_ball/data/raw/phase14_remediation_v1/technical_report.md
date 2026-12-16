# Phase 14R cutoff-safe predictor reconstruction

**Ready for independent research review. The frozen Phase 14A evaluation and original intake releases remain on hold.** The new local release contains 1,070 development entrants and 340 historical entrants with identical schemas and 21 frozen static predictor fields. It also contains the deterministic regional elite count in a separate table. Its only rating inputs are reconstructed from a consistent prior-stored-date cutoff. Source archives are retrospective, and the reconstruction changes the feature values used to fit the original frozen parameters. The release records `historical_source_certified=false`, `evaluation_ready=false` and `evaluation_type=reconstructed_retrospective`. The original models, contracts and evaluation protocol retain their hashes.

## Confirmed exposure and additional dependencies

MacFax revision `7bcbfd5` runs the full-season national averages, ratings, HCA and sigma before the pre-tournament chain. The pre-tournament efficiency and four-factor commands read the shared national row. SOS uses the resulting pre-labeled opponent ratings. Trapezoid and the two residual features inherit the same dependency. The vintage WAB helper also resolves opponents through `TeamSeasonRatings.objects`, whose default manager selects post-tournament ratings. That is a separate confirmed path even with a filtered game list.

The November 19 and November 21 backups match the `e0fc218` v3 export across all 21 seasons for all ten projected rating, schedule and record fields in the archive comparison. The two archives each show at least **2,533 later games** in the normalizer query scope and **340,358.20 later possession-side credits** in the actual aggregation. A game can contribute two credits because the original routine adds the average of the two possession estimates once for each eligible team side. The per-season comparison admits even same-date finals on the pre side and uses only prior or same-date box metadata and the stored season totals. The possession proof establishes that later games contributed to the arithmetic in every season and does not read later scores, opponents or box values. The lower-bound fraction of stored possessions varies from 1.81% to 2.70%. The two archive counts are separate checks of the same vintage.

Raw free throws and games played have no direct dependency on national normalizers. Their original date-inclusive scopes could count unavailable or administrative rows. PQ200 and prior retention have separate game and identity exposure. Source evidence did not establish post-cutoff player-performance leakage into the existing PQ fields. The replays show the effect of the changed eligible input scope and do not establish when a provider first published an individual box or identity record. Independently audited AP polls, seeds and region assignments have no rating path. The previously established 2026 neutral-site revision `1aa489c` and the SOS cancellation revision `6f56386` are methodology changes distinct from the legacy contamination.

[Source code lineage](source_lineage.json) · [V3 archive matches](v3_archive_parity.csv) · [Exposure by predictor family](development_and_historical_exposure.csv) · [Distinct game bounds](archived_normalizer_exposure.csv) · [Possession bounds](archived_possession_exposure.csv)

## Season differences

AdjEM statistics compare the pinned legacy entrant predictors with the corrected entrant predictors. They combine the cutoff, input-quality and methodology changes documented below. Trapezoid columns count entrants moving inside or outside. The upper-bound calculation is separate from the corrected input mask.

| Season | Later games at least | Later possession-side credits at least | Corrected normalizer games | AdjEM mean absolute | Median absolute | Maximum absolute | Spearman | Into / out of Trapezoid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2005 | 103 | 13,500 | 4,084 | 0.2258 | 0.1563 | 1.1682 | 0.99838 | 1 / 1 |
| 2006 | 102 | 13,422 | 4,526 | 0.1461 | 0.0412 | 1.0142 | 0.99873 | 0 / 0 |
| 2007 | 95 | 12,340 | 4,830 | 0.1912 | 0.0545 | 1.2592 | 0.99659 | 1 / 1 |
| 2008 | 112 | 14,923 | 4,974 | 0.1517 | 0.0489 | 1.3468 | 0.99886 | 0 / 1 |
| 2009 | 127 | 17,027 | 5,210 | 0.1043 | 0.0413 | 0.8474 | 0.99913 | 0 / 0 |
| 2010 | 126 | 16,781 | 5,240 | 0.1031 | 0.0266 | 0.9593 | 0.99899 | 0 / 1 |
| 2011 | 138 | 18,070 | 5,231 | 0.1456 | 0.0381 | 1.2096 | 0.99924 | 0 / 0 |
| 2012 | 98 | 12,923 | 4,597 | 0.1394 | 0.0727 | 1.0372 | 0.99893 | 0 / 0 |
| 2013 | 114 | 14,577 | 4,584 | 0.1160 | 0.0869 | 0.5595 | 0.99901 | 1 / 2 |
| 2014 | 146 | 19,261 | 5,330 | 0.1926 | 0.0880 | 1.2835 | 0.99912 | 1 / 2 |
| 2015 | 145 | 19,277 | 5,325 | 0.1499 | 0.0604 | 0.8418 | 0.99950 | 1 / 1 |
| 2016 | 147 | 20,325 | 5,342 | 0.1633 | 0.0380 | 1.8336 | 0.99782 | 0 / 0 |
| 2017 | 133 | 18,447 | 5,359 | 0.1618 | 0.0528 | 0.8652 | 0.99760 | 1 / 0 |
| 2018 | 134 | 18,855 | 5,381 | 0.1720 | 0.1028 | 0.9757 | 0.99943 | 1 / 0 |
| 2019 | 137 | 19,396 | 5,438 | 0.2364 | 0.0759 | 1.4827 | 0.99771 | 1 / 1 |
| 2021 | 90 | 11,947 | 3,838 | 0.3224 | 0.2125 | 1.7053 | 0.99656 | 0 / 1 |
| 2022 | 132 | 17,663 | 5,324 | 0.1664 | 0.0589 | 1.1150 | 0.99737 | 2 / 2 |
| 2023 | 113 | 15,241 | 5,587 | 0.1879 | 0.0471 | 1.1101 | 0.99679 | 0 / 0 |
| 2024 | 113 | 15,422 | 5,573 | 0.1824 | 0.0707 | 1.0576 | 0.99832 | 0 / 0 |
| 2025 | 123 | 16,757 | 5,613 | 0.1359 | 0.0572 | 1.0216 | 0.99947 | 0 / 0 |
| 2026 | 105 | 14,203 | 5,632 | 0.2837 | 0.2206 | 1.3492 | 0.99863 | 1 / 1 |

The population-weighted mean absolute difference from the Phase 5 strict prototype across comparable development national rows is 0.0253 AdjEM and 0.0052 possessions of tempo. The maximum differences are 1.3441 and 0.4819, respectively. The Phase 5 comparison changes the underlying date mask and archived box scope as well as convergence and other controls. It gives the scale of departure from the prototype. The observed legacy-versus-corrected differences do not identify the isolated effect of the contaminated normalization.

[Entrant differences, all 21 static fields](predictor_differences.csv) · [National ratings and prototype comparison](national_rating_differences.csv)

## Corrected cutoff and rating lineage

- A game needs an archived final status, a stored date strictly before Selection Sunday, two positive unequal scores and no established administrative or unplayed adjudication. The archive provides no uniform wall-clock final timestamp. The date rule is applied identically in development and historical seasons. It excludes 233 same-stored-date D1 finals, including 32 that earlier reviews supported including under less restrictive date or evidence rules. The ledger also identifies 21 verified administrative D1 records, 21 nonfinal rows and 1,665 D1 records with a zero placeholder or unverified competitive score. The last group has no blanket administrative certification. It receives no valid game credit.
- The national rating calculations use 107,018 D1 games with two reconciled box sides, verified shooting arithmetic, positive possessions, known site and usable duration. Average possessions per game are the mean of `FGA − OREB + TOV + 0.44 × FTA` on the two sides. The box convention follows MacFax for ORtg, per-40 tempo, eFG, TO, ORB and free-throw rate. The iterative efficiency replay initializes with cutoff national averages, applies site and possession-weighted recency, and freezes the schedule-importance weights at the Phase 5 adaptive iteration. Dynamic shrinkage anchors to cutoff averages. The pace adjustment blends the opponent pace and cutoff national pace as in the Phase 5 prototype. Four-factor adjustment uses the Phase 5 opponent-ratio formulas, with a factor-specific denominator where raw observations are undefined.
- Older MacFax production initialized from team raw metrics and used an unblended opponent pace ratio and venue elevation. Historical exact runtime configuration and timestamped elevation inputs remain unverified. This reconstruction uses the two supported neutral-site indicators and excludes elevation and BPR priors. The method remains a research replay with documented differences from production. ORtg, DRtg and tempo each meet a maximum component change below 0.001 in 46–79 iterations. Four-factor changes fall below 0.01 in 52–76 iterations.
- Season-level D1 designation comes from season-specific ESPN metadata and recorded membership rulings. Of 315 schedule-derived designations in early seasons, 314 have independent same-season conference corroboration in the authorized local table. One unmatched designation, South Dakota State in 2005, is held outside the rating population. Its otherwise eligible games can count toward an existing D1 opponent's all-opponent record. A team must also have a valid eligible paired box for national rating and ranking membership. The Trapezoid population excludes reclassifying teams using historical season tags. Contemporary versions of every membership ruling and transition tag are unavailable.
- SOS applies the MacFax baseline logistic scale to eligible D1 opponents rated at the same cutoff. SOS and WAB admit eligible score-only finals when both teams have cutoff ratings and site evidence. The vintage schedule queries started from team-box rows. WAB uses a cutoff national rank-45 bubble team, harmonic tempo, multiplicative efficiencies and a CDF. Home-court advantage is the mean eligible home residual against corrected neutral strength, and sigma is the eligible final-margin residual standard deviation. Across seasons, reconstructed HCA is 2.90–4.23 and sigma is 9.88–10.77 points. WAB is standardized over active eligible national D1 teams. These are in-sample schedule normalizers. Trapezoid boundaries and residual features use the corrected national snapshot and its eligible game mask.
- The same frozen formula computes PQ200 from validated player boxes. Its per-40 numerator is points plus rebounds, assists, steals and blocks, minus missed field goals, missed free throws and turnovers. The 200-minute prior shrinks to the eligible national mean weighted by minutes. Rotation requires 20% of available individual minutes. The original dual 90% game and minute requirements still apply. Prior retention uses only previous-season and current-season eligible appearances linked by both MacFax and provider IDs under the original coverage rules. The pin for the cancelled 2020 season is a D1 regular-season-only donor through March 12. It creates no entrant or rating snapshot for 2020. The player-source reconciliation found 0 mismatches among matched cutoff keys. Missing source boxes remain missing. The date when every historical player identifier became available is unresolved, and retrospective identity merges may remain in the provider data.
- The two original bracket sources stay pinned, including ten corroborated and six retrospective development editions and five independently verified historical announced editions. The separate `d_em_region_elite` sidecar counts other teams in the announced region at or above the field's tenth-highest corrected AdjEM. It uses announced region assignments and contains no realized advancement. Regeneration of learned `x_em_burden` belongs to statistical revalidation. Earlier rankings supply AP fields unchanged and 26 means verified unranked. Some early Week 6 editions lack a day-level publication date in the Phase 14B inventory, though their early-season edition and complete rank lists were independently verified.

[Cutoff ledger](game_eligibility.csv.gz) · [Cutoff counts and reasons](cutoff_exclusions_by_season.csv) · [Membership provenance](d1_membership_provenance.csv.gz) · [Normalizers and convergence](national_normalizers.csv) · [Ratings](national_rating_snapshots.csv.gz) · [PQ reconciliation](pq_box_reconciliation.csv) · [National PQ coverage](national_pq_coverage.csv) · [Feature definitions](feature_dictionary.csv)

## Coverage and predictor impact

All fields retain the complete announced field and canonical entrant keys. The eight partially populated fields below carry nulls. The remaining 13 static fields are complete. The Phase 5 strict shooting gate requires 90% verified D1 sides with positive aggregate attempts. It was absent from the original stored FT column, accounting for the change in missingness. Residuals retain the 10-game and 90% gates. Early box coverage limits remain most pronounced in 2005, 2012 and 2013. Prior retention also requires usable prior national and program histories, including a missing prior donor for 2005.

| Predictor | Development missing / 1,070 | Historical missing / 340 |
| --- | ---: | ---: || `ft_pct` | 158 | 1 |
| `game_recent10_change` | 176 | 1 |
| `pq_cast` | 184 | 19 |
| `pq_depth` | 184 | 19 |
| `pq_dispersion` | 184 | 19 |
| `pq_retained` | 358 | 26 |
| `pq_rotation` | 184 | 19 |
| `raw_under10` | 158 | 1 |

On comparable values, SOS rank changed for 1,018 entrants, up to 39 ranks. WAB z changed for all 1,410 entrants, by up to 0.469 standard deviations. Adjusted DRB, ORB and opponent turnover changes reached 5.787, 2.068 and 0.516 percentage points. Trapezoid flags changed for 25 entrants. The largest differences were 6.84 percentage points for underperformance share, 6.66 points per 100 possessions for recent adjusted form, 0.171 PQ units for rotation, and 4.58 percentage points for retained prior value. AP and seed fields retained exact numeric parity. No PQ field gained or lost a null versus the pinned legacy inputs.

[Coverage by season and predictor](entrant_feature_coverage.csv) · [PQ entrant gates and missingness reasons](entrant_pq_coverage.csv) · [Predictor difference details](predictor_differences.csv)

## Verification and reproduction

All 107,018 corrected normalizer games pass the prior-date rule. The replay's six future-game, future-membership and future-player mutation checks match the complete static pipeline bit for bit. The independent verifier tests an internally consistent game with team boxes and player scoring, both with and without eligible dates. Post-cutoff, same-date, administrative and unplayed variants leave the national ratings, the frozen-schema table, PQ200, prior retention and regional elite counts unchanged. The eligible earlier-date positive control changes the national ratings and the entrant predictor table, including PQ200 rotation.

The main run took 73.8 seconds and used 1088 MiB peak RSS. The independent pipeline check took 31.8 seconds and used 670 MiB. The main private output was 2.54 MiB. The only PostgreSQL tooling used was `pg_restore --data-only -t … -f -` on local backup files with projected output and no database connection. There were no live database queries or writes, production calls, external downloads, model operations or access to 2022–2026 tournament evaluation outcomes.

From the regression repository root, use an unused destination under the Phase 14R private directory. The scripts stop if their output files already exist.

```bash
p=crystal_ball/scripts/phase14_remediation_v1
out=crystal_ball/data/raw/phase14_remediation_v1/reproduction
.venv/bin/python -B "$p/run.py" --output "$out"
.venv/bin/python -B "$p/tests/verify.py" --release "$out"
.venv/bin/python -B "$p/tests/normalizers.py" --release "$out"
.venv/bin/python -B "$p/report.py" --release "$out"
```

Two repositories stayed at their initial heads. Regression `732afa7bd573b8f9a855db1e3a64417ec1bac30e` has the new isolated untracked scripts and its original untracked work. MacFax `fd29e143a6958e8799ae35bfd4db3b1aceb15836` retains its original four edits and tracked diff SHA-256 `6d5bd4976c41e1eeed5003a097629499f85a8ff1a619a4c4f9b43ad975137619`. MacFax files, database, configurations, services and containers were untouched. There were no commits or pushes.

[Validation summary](validation_summary.json) · [Mutation checks](cutoff_invariance.csv) · [Independent verification](independent_validation.json) · [Input and output SHA-256 manifest](release_verification.json)

## Readiness recommendation

The corrected data support an explicitly retrospective research reconstruction and are ready for independent data review. Keep this release outside the original Phase 14A evaluation protocol. The vintage contamination affects the original development features as well as the historical candidates, so the frozen parameters cannot establish a clean historical evaluation. An independently reviewed revision needs corrected development revalidation and newly generated learned bracket features before historical statistical evaluation. The date rule, retrospective provider corrections, incomplete box seasons and historically uncertified membership and identity metadata remain part of any interpretation.
