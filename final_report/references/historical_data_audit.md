# Phase 14B final audit · retrospective intake hold

**Do not generate frozen forecasts from this intake.** The legacy v3 ratings are traceable to the November 13, 2026 MacFax rebuild. That build reused national normalization computed from the full season, including games after Selection Sunday, in its pre-tournament pass. This is confirmed post-cutoff input to the legacy predictors. The official intake remains closed. The separate retrospective directory contains the verified bracket files and provenance with `historical_source_certified=false`, `evaluation_type=reconstructed_retrospective` and `evaluation_ready=false`. Its predictor file is withheld. [Validation and hashes](validation_summary.json) · [Retrospective provenance](../provenance.json)

## Rating lineage and drift

The committed v3 export at regression commit `e0fc218` reconciles to the original interim export at six-decimal writer precision. The November 19 and 21 MacFax backups independently match v3 AdjEM for every national team row in each of the five seasons. The October 30 backup has a different, June-dated vintage and incomplete overlap. Git revision `7bcbfd5` documents the November 13 backfill, and its runner writes full-season national averages before the pre-tournament rating and four-factor passes. Those commands use the season’s shared national average row. Both matching backups show a stored normalizer game count larger than the number of distinct final games with an eligible D1 box side on or before the stored cutoff date. The count comparison admits every same-date final and uses no later scores. It therefore gives a lower bound on the post-cutoff exposure. A clean as-of rerun has not been established.

| Season | Entrants with changed AdjEM | Mean absolute change | Median absolute change | Max absolute change | Spearman | Trapezoid flips | Later games in archived normalizer, at least |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2022 | 0 / 68 | 0 | 0 | 0 | 1.000000 | 0 | 132 |
| 2023 | 0 / 68 | 0 | 0 | 0 | 1.000000 | 0 | 113 |
| 2024 | 0 / 68 | 0 | 0 | 0 | 1.000000 | 0 | 113 |
| 2025 | 0 / 68 | 0 | 0 | 0 | 1.000000 | 0 | 123 |
| 2026 | 68 / 68 | 0.202278 | 0.155800 | 0.748900 | 0.999046 | 0 | 105 |

2026 drift matches the neutral-site fix in MacFax revision `1aa489c`. Its same-data replay documents 589 NCAA-sourced neutral games whose team-box location fields had been treated as home or away. The measured national AdjEM mean change of 0.141618 and maximum of 0.748900 match the commit’s pre-tournament comparison at its published precision. The audit distinguishes this methodology correction from the older full-season normalization. The separate SOS change in `6f56386` also altered cancellation handling. Trapezoid boundaries were applied separately to each vintage’s national non-reclassifying population. Neither the entrant nor comparable national flags changed.

The frozen inputs with verified lineage dependencies are AdjEM, all three included adjusted four-factor fields, both residual features, the Trapezoid indicator, SOS rank and WAB z-score. A date mask around the residual calculation leaves these upstream dependencies in place. The exact historical availability of individual game finals is a separate uncertainty. These findings establish leakage through a shared full-season input. They do not identify a particular NCAA tournament result as an observed predictor or as a cause of the 2026 drift. [Backup matches](v3_archive_matches.csv) · [Normalizer counts](normalizer_cutoff_counts.csv) · [Rating and Trapezoid drift](adj_em_and_trapezoid_drift.csv) · [Code lineage](rating_lineage.json)

## Selection Sunday availability

The audit compared the same 51 games across the October 30 and November 21 archives, matched teams, date and provider identity, and looked for an independently useful provider status or time. Twenty-six games had an earlier civil play date corroborated by the archived provider tip and the local authorized regular-season table using both team IDs and the oriented final score. They enter the conservative date-based sensitivity. The other 25 games are omitted from that sensitivity. Neither archive supplied a certified wall-clock final for them. The 2026 Big Ten final’s official game book suggests a nominal 5:29 p.m. Eastern finish, but its game time and duration do not certify the actual tip or when the final became available. That game is among the 25 omitted. The cutoff was the published 6 p.m. Eastern broadcast time in each season. [Game evidence](target_game_evidence.csv) · [Broadcast and source references](target_game_sources.json) · [2026 official Big Ten final game book](https://mgoblue.com/documents/download/2026/3/15/20260315-bkm-purdue.PDF)

| Season | Stored Selection Sunday date | Earlier date corroborated | Time unverified | Raw under-10 changed | Recent-form changed |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2022 | 13 | 8 | 5 | 8 | 8 |
| 2023 | 12 | 7 | 5 | 8 | 9 |
| 2024 | 11 | 6 | 5 | 7 | 7 |
| 2025 | 10 | 5 | 5 | 7 | 7 |
| 2026 | 5 | 0 | 5 | 7 | 7 |

At the unchanged 10-game and 90% quality gates, both residual predictors remain populated for all 340 entrants. The date sensitivity changed one or both fields for 38 entrant-seasons. Maximum differences were 2.585 percentage points for the under-10 share and 4.451 points per 100 possessions for recent form. Excluding all 51 stored-date games, with the administrative rows excluded as well, changed both fields for 70 entrant-seasons. Its largest recent-form change was 4.707. All residual comparisons hold the archived ratings fixed so they isolate game selection. Their output is an audit, not a repaired predictor table. [Per-season sensitivity and missingness](sensitivity_by_season.csv) · [Affected canonical entrant IDs](affected_entrant_deltas.csv)

Restoring the 26 earlier-date games changes the national PQ200 baseline in the affected seasons and can change measured team values through prior retention even when a team had no restored game. Rotation and cast changed for 254 entrant-seasons each, depth and dispersion for 253 each, and prior retention for 226. No field gained or lost a missing value. Rotation changed by at most 0.194 PQ points, and retention by at most 5.021 percentage points. The original player quality and prior retention rules are unchanged. [PQ replay and scope rules](sensitivity_manifest.json) · [National coverage and thresholds](national_pq_scope_sensitivity.csv)

## Administrative finals

All 16 nominated rows were confirmed administrative or unplayed. Ten were in 2022, comprising six NEC forfeits, two Prairie View A&M cancellations, and two Lamar cancellations with administrative treatment. The other six were in 2023 after New Mexico State shut down its season. There were no confirmed competitive games and no unresolved cases in this set. The local provider metadata carries placeholder 2–0 scores and no usable competitive status for these rows. [NEC official schedule](https://necsports.com/schedule.aspx?schedule=9324) · [Sacred Heart schedule](https://sacredheartpioneers.com/sports/mens-basketball/schedule/2021-22) · [Wagner schedule](https://wagnerathletics.com/sports/mens-basketball/schedule/2021-22?grid=true) · [Prairie View A&M notice](https://pvpanthers.com/news/2022/1/2/mens-basketball-continues-to-be-on-pause-due-to-covid-19-protocols.aspx?path=asmt) · [New Mexico State 2022 notice](https://nmstatesports.com/news/2022/1/7/mens-basketball-south-texas-showdown-on-tap-as-nm-state-tangles-with-utrgv.aspx) · [Grand Canyon notice](https://gculopes.com/news/2022/1/7/mens-basketball-lopes-game-at-lamar-canceled) · [WAC schedule](https://wacsports.com/schedule.aspx?schedule=3282) · [WAC statement reported by AP](https://www.nbcsports.com/college-basketball/news/wac-deems-new-mexico-states-remaining-games-as-forfeits)

The denominator-only counterfactual added 20 team-game sides and 4,000 possible player minutes for 2022, and 12 sides and 2,400 possible minutes for 2023. The box quality rules admitted none of the added sides. No entrant’s PQ200, retained production or missingness changed in any season. Separately, dropping the administrative rows from the legacy residual window changed one 2023 recent-form value by 1.433 points per 100. The under-10 share stayed unchanged for every entrant. [Game-by-game adjudication](target_game_evidence.csv) · [Administrative counterfactual](sensitivity_by_season.csv)

## Validation, reproduction and release status

The original validator was run unmodified from the project root. It returned exit 1 because `predictors.csv` was withheld from the official location. Its graph checks passed all five announced brackets in the separate local directory, comprising 340 entrants and 335 slots, with exact seed parity. Byte-level SHA-256 values for the two available tables, provenance, and original withheld draft are recorded in the validation summary. That report also records that the complete retrospective intake is unavailable.

To reproduce from the regression project root using the pinned private sources:

```bash
p=crystal_ball/scripts/phase14_retrospective_v1
.venv/bin/python -B "$p/backups.py"
.venv/bin/python -B "$p/lineage.py"
.venv/bin/python -B "$p/game_evidence.py"
.venv/bin/python -B "$p/sensitivities.py"
.venv/bin/python -B "$p/finish.py"
```

The archive audit took 10.5 seconds, the lineage check 10.0, target game matching 0.8, and the sensitivity replay 33.7. Peak memory was about 563 MiB in the sensitivity replay, and the private output is approximately 1.1 MiB. The archival comparisons streamed only required local fields. The data and source materials remain local and Git-ignored. Regression stayed at `732afa7` and MacFax at `fd29e14`. MacFax retained the same four existing tracked edits and identical diff hash. The frozen Phase 14A inputs, validator, previous drafts and acquisition releases retained their hashes. No models were run and no NCAA tournament evaluation outcomes were accessed. No files were committed or pushed, and no MacFax database, service, configuration or checkout was modified.

The original dataset is useful for documenting the historical replay and source drift. It cannot support a defensible frozen retrospective forecast evaluation under the stated no-confirmed-post-cutoff rule. A separately approved vintage with cutoff-safe normalizers and a full dependency audit would be needed before forecasting. No substituted predictors or estimates were released here.
