# Phase 5A: availability and hypothesis audit

Run from the DATA 5600 repository root:

```sh
uv run python crystal_ball/scripts/05a_existing_features.py
```

The script builds 14 features from development-only national v3 rows, saves a keyed predictor-only table, and reports descriptive outcome counts. Exact MacFax trapezoid margin is undefined outside the horizontal bounds; the separate extended margin is an experiment, not the original metric. The v3 national non-reclassifying population approximates the API universe, so check parity on server.

Database commands (use existing authorized MacFax PostgreSQL access, local or server):

```sh
psql -X -v ON_ERROR_STOP=1 -d macfax -f crystal_ball/scripts/05a_macfax_coverage.sql > crystal_ball/results/phase5a/macfax_coverage.txt
```

After successful coverage review, optionally export the preselection D1 team-game data:

```sh
mkdir -p crystal_ball/data/raw
psql -X -q -v ON_ERROR_STOP=1 -d macfax -f crystal_ball/scripts/05b_game_extract.sql > crystal_ball/data/raw/phase5_team_games.csv
```

The SQL files were constructed from inspected repository schema, not executed against the live database. Both transactions are read-only. Do not treat absent scoring events as zero runs. The export validates scoring totals and available cumulative scores, though totals alone cannot prove event-order accuracy. Review game/side key uniqueness, box coverage, chronology, and scoring coverage before feature aggregation. Avoid committing raw exports or credentials. No historical test outcome comparisons were made. Existing box-score roster extraction can be reused with identity/coverage review; pre-2025 RAPM stints are invalid per MacFax's own constants. No new BPR ratings or predictive regressions were fitted.
