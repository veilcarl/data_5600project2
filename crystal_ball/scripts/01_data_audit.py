"""Phase 1: audit the NCAA Crystal Ball v3 data; write v4 only with --write.
Run from repository root: uv run python crystal_ball/scripts/01_data_audit.py
"""
from pathlib import Path
import argparse
import hashlib
import json
import polars as pl

SOURCE = Path('data/processed/champion_checklist_v3.csv')
ROOT = Path('crystal_ball')
DEV = [y for y in range(2005, 2022) if y != 2020]
TEST = list(range(2022, 2027))
YEARS = DEV + TEST
KEY = ['season', 'team_id']
LABELS = ['first_four', 'rounds_won', 'made_r32', 'made_s16', 'made_e8', 'made_f4', 'champion']
FLAGS = ['is_reclassifying', 'made_tournament', 'first_four', 'made_r32', 'made_s16', 'made_e8', 'made_f4', 'champion', 'exp_censored', 'roster_lookback_censored']
META = ['season', 'team_id', 'team', 'team_slug', 'is_reclassifying', 'made_tournament']
QUALITY = ['opp_box_coverage', 'location_quality', 'team_min_obs', 'min_closure_pct', 'roster_quality', 'exp_censored', 'roster_lookback_censored', 'ncaa_filled_min_pct', 'player_data_games_pct', 'data_issue']
FEATURE_GROUPS = {
    'tournament': ['tournament_seed', 'log_seed'],
    'efficiency': ['adj_o', 'adj_d', 'adj_em', 'adj_tempo', 'rank_adj_o', 'rank_adj_d', 'rank_adj_em'],
    'four_factors': ['adj_efg_pct', 'adj_opp_efg_pct', 'adj_efg_margin', 'adj_tov_pct', 'adj_opp_tov_pct', 'adj_tov_edge', 'adj_orb_pct', 'adj_drb_pct', 'adj_reb_edge', 'adj_ftr', 'adj_opp_ftr', 'adj_ftr_margin', 'ffi_adj'],
    'resume': ['conference', 'games_played', 'wins', 'losses', 'win_pct', 'wab', 'wab_z', 'sos_rank', 'sos_z', 'ap_poll_week6', 'd1_games', 'd1_wins', 'd1_losses', 'road_games', 'road_wins', 'road_win_pct', 'neutral_games', 'neutral_wins', 'q1_games', 'q1_wins'],
    'shooting': ['total_fg3m', 'total_fg3a', 'three_pt_pct', 'total_ftm', 'total_fta', 'ft_pct', 'fga', 'fg3a', 'three_par', 'opp_fga', 'opp_fg3a', 'opp_three_par'],
    'recent_and_close_games': ['last10_wins', 'last10_avg_margin', 'close5_games', 'close5_wins', 'ot_games', 'ot_wins'],
    'roster': ['ret_same_min_pct', 'transfer_min_pct', 'newcomer_min_pct', 'ret_prior_min_pct', 'ret_same_pts_pct', 'exp_prior_seasons'],
}
CANDIDATES = [c for group in FEATURE_GROUPS.values() for c in group]
BASELINE = ['adj_em', 'wab_z', 'sos_rank', 'sos_z', 'tournament_seed', 'log_seed']


def require(condition, message):
    if not condition:
        raise ValueError(message)


def coverage(frame, split):
    rows = []
    for c in frame.columns:
        s = frame[c]
        missing = s.null_count()
        infinite = int((s.is_infinite().fill_null(False)).sum()) if s.dtype in (pl.Float32, pl.Float64) else 0
        rows.append({'split': split, 'column': c, 'dtype': str(s.dtype),
                     'rows': frame.height, 'missing': missing, 'infinite': infinite,
                     'missing_pct': round(100 * missing / frame.height, 2)})
    return pl.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true', help='Materialize audited modeling datasets')
    args = parser.parse_args()
    require(SOURCE.is_file(), f'Source not found: {SOURCE}. Run from repo root.')
    raw = pl.read_csv(SOURCE, infer_schema_length=None, schema_overrides={c: pl.String for c in FLAGS})
    print(f'Raw dataset: {raw.height:,} rows x {raw.width} columns')
    print('Source SHA256:', hashlib.sha256(SOURCE.read_bytes()).hexdigest())
    expected = set(META + LABELS + QUALITY + CANDIDATES) - {'log_seed', 'sos_z'}
    missing = sorted(expected - set(raw.columns))
    unknown = sorted(set(raw.columns) - expected)
    require(not missing, f'Expected columns missing: {missing}')
    require(not unknown, f'Unclassified columns (review before proceeding): {unknown}')
    raw = raw.with_columns(pl.col(pl.Float32, pl.Float64).fill_nan(None))
    # Parse Boolean flags explicitly; preserve nulls on non-tournament outcome rows.
    for c in FLAGS:
        s = pl.col(c).str.strip_chars().str.to_lowercase()
        valid = s.is_in(['true', 'false', '1', '0', 't', 'f'])
        require(raw.filter(s.is_not_null() & ~valid).is_empty(), f'Unexpected boolean encoding: {c}')
        raw = raw.with_columns(pl.when(s.is_in(['true', '1', 't'])).then(True)
                               .when(s.is_in(['false', '0', 'f'])).then(False)
                               .otherwise(None).alias(c))
    require(raw.select(pl.any_horizontal(pl.col(KEY).is_null()).any()).item() is False, 'Null team-season key')
    require(raw.select(KEY).is_duplicated().sum() == 0, 'Duplicate team-season keys')
    historical = raw.filter(pl.col('season').is_in(YEARS))
    print('Rows outside historical years:', raw.height - historical.height)
    require(sorted(historical['season'].unique().to_list()) == YEARS, 'Missing expected season')
    for c in ['made_tournament', 'is_reclassifying']:
        require(historical[c].null_count() == 0, f'Missing eligibility flag: {c}')
    require(historical.filter(pl.col('made_tournament') != pl.col('tournament_seed').is_not_null()).is_empty(), 'Seed/field indicator mismatch')
    require(historical.filter(pl.col('made_tournament') & pl.col('is_reclassifying')).is_empty(), 'Seeded team flagged reclassifying: investigate, do not silently drop')
    eligible = historical.filter(~pl.col('is_reclassifying'))
    # Preserve existing all-D1 wab_z; reproduce cb_model_check.py SOS z-score before field filtering.
    eligible = eligible.with_columns(((pl.col('sos_rank') - pl.col('sos_rank').mean().over('season')) /
                                      pl.col('sos_rank').std(ddof=1).over('season')).alias('sos_z'))
    field = eligible.filter(pl.col('made_tournament')).with_columns(pl.col('tournament_seed').cast(pl.Float64).log().alias('log_seed')).sort(KEY)
    require(field.filter(~pl.col('tournament_seed').is_in([float(i) for i in range(1, 17)])).is_empty(), 'Invalid seed')
    require(field.select(pl.any_horizontal(pl.col(LABELS).is_null()).any()).item() is False, 'Null outcome in tournament field')
    require(field.filter(~pl.col('rounds_won').is_in([float(i) for i in range(7)])).is_empty(), 'Invalid rounds_won')
    require(field.filter(pl.col('champion') != (pl.col('rounds_won') == 6)).is_empty(), 'Champion label mismatch')
    for c, k in [('made_r32', 1), ('made_s16', 2), ('made_e8', 3), ('made_f4', 4)]:
        require(field.filter(pl.col(c) != (pl.col('rounds_won') >= k)).is_empty(), f'Outcome mismatch: {c}')
    for c in BASELINE:
        require(field.filter(pl.col(c).is_null() | ~pl.col(c).cast(pl.Float64).is_finite()).is_empty(), f'Missing or invalid baseline predictor: {c}')
    season_audit = field.group_by('season').agg(
        pl.len().alias('teams'), pl.col('champion').sum().alias('champions'),
        pl.col('first_four').sum().alias('opening_round_teams'),
        pl.col('rounds_won').sum().alias('total_round_wins'),
        *[(pl.col('rounds_won') >= k).sum().alias(f'advance_{k}') for k in range(1, 7)],
    ).sort('season')
    for r in season_audit.iter_rows(named=True):
        y = r['season']
        expected_n = 65 if y <= 2010 else 68
        expected_ff = 2 if y <= 2010 else 8
        require((r['teams'], r['champions'], r['opening_round_teams'], r['total_round_wins']) == (expected_n, 1, expected_ff, 63), f'Field/outcome closure failed: {r}')
        require([r[f'advance_{k}'] for k in range(1, 7)] == [32, 16, 8, 4, 2, 1], f'Advancement closure failed: {r}')
    dev = field.filter(pl.col('season').is_in(DEV))
    test = field.filter(pl.col('season').is_in(TEST))
    # Coverage is structural only; no predictor/outcome association analysis on 2022–26.
    cov = pl.concat([coverage(dev, 'development'), coverage(test, 'historical_test')])
    yearly = pl.concat([coverage(field.filter(pl.col('season') == y), str(y)) for y in YEARS])
    quality = field.group_by(['season', 'roster_quality', 'location_quality']).len().sort(['season', 'roster_quality', 'location_quality'])
    issues = field.group_by('season').agg(pl.col('data_issue').is_not_null().sum().alias('flagged_rows'),
                                         pl.col('player_data_games_pct').mean().alias('mean_player_coverage'),
                                         pl.col('min_closure_pct').mean().alias('mean_minute_closure'),
                                         pl.col('opp_box_coverage').mean().alias('mean_opp_box_coverage')).sort('season')
    manifest = []
    for c in field.columns:
        group = next((g for g, cs in FEATURE_GROUPS.items() if c in cs), None)
        role = 'candidate' if group else 'outcome' if c in LABELS else 'quality' if c in QUALITY else 'metadata'
        manifest.append({'column': c, 'role': role, 'group': group or '', 'dtype': str(field[c].dtype),
                         'baseline': c in BASELINE, 'requires_review': c in FEATURE_GROUPS['roster'] or c in ['conference','ap_poll_week6','road_games','road_wins','road_win_pct','neutral_games','neutral_wins','q1_games','q1_wins']})
    reports = ROOT / 'results' / 'phase1'
    reports.mkdir(parents=True, exist_ok=True)
    season_audit.write_csv(reports / 'season_audit.csv')
    cov.write_csv(reports / 'column_coverage.csv')
    yearly.write_csv(reports / 'coverage_by_season.csv')
    quality.write_csv(reports / 'quality_by_season.csv')
    issues.write_csv(reports / 'issues_by_season.csv')
    pl.DataFrame(manifest).write_csv(reports / 'predictor_inventory.csv')
    print('\nSeason audit:')
    print(season_audit.select(['season','teams','champions','opening_round_teams','total_round_wins']).to_dicts())
    print(f'Field: {field.height:,} rows; development: {dev.height:,} rows / {len(DEV)} seasons; historical test: {test.height:,} rows / {len(TEST)} seasons')
    print(f'Candidate columns: {len(CANDIDATES)}; outcomes: {len(LABELS)}; metadata: {len(META)}; quality: {len(QUALITY)}')
    print('\nDevelopment candidate coverage (missing or nonfinite):')
    print(cov.filter((pl.col('split') == 'development') & pl.col('column').is_in(CANDIDATES) & ((pl.col('missing') > 0) | (pl.col('infinite') > 0))).select(['column','missing','infinite','missing_pct']).sort('missing_pct', descending=True).to_dicts())
    print('\nQuality and coverage reports:', reports)
    print('PASS: structural checks. Feature provenance and coverage still require review.')
    if args.write:
        out = ROOT / 'data' / 'modeling'
        out.mkdir(parents=True, exist_ok=True)
        for name, frame in [('crystal_ball_v4', field), ('development', dev), ('historical_test', test)]:
            frame.write_parquet(out / f'{name}.parquet')
        (out / 'feature_manifest.json').write_text(json.dumps({'keys':KEY, 'candidate_groups':FEATURE_GROUPS, 'labels':LABELS, 'quality':QUALITY, 'metadata':META, 'development_seasons':DEV, 'historical_test_seasons':TEST, 'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest()}, indent=2) + '\n')
        print('Wrote modeling datasets and manifest to', out)
    else:
        print('Audit only: run with --write after reviewing reports.')


if __name__ == '__main__':
    main()
