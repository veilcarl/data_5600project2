\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '75s';
SET LOCAL lock_timeout = '2s';
SET LOCAL search_path = public, pg_catalog;
SET LOCAL TIME ZONE 'UTC';

-- Broad historical game date admits same-day rows for review, never as confirmed features.
-- A missing 2020 cutoff is intentional. Those regular-season rows are continuity history.
COPY (
  WITH games AS MATERIALIZED (
    SELECT g.id, g.season_year, g.game_date, g.start_time_utc,
           s.selection_sunday_date, g.home_team_id, g.away_team_id,
           g.home_score, g.away_score, g.period_count,
           g.source, g.source_game_id,
           NULLIF(:'forecast_utc', '')::timestamptz AS forecast_utc
    FROM core_game AS g
    JOIN core_season AS s ON s.year = g.season_year
    WHERE g.season_year = :season
      AND g.status = 'final'
      AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
      AND (g.home_score > 0 OR g.away_score > 0)
      AND (g.season_year = 2020 OR g.game_date <= s.selection_sunday_date)
      AND EXISTS (
        SELECT 1 FROM core_teamseasonmembership AS m
        WHERE m.season_id = s.id AND m.team_id = g.home_team_id AND m.is_d1
      )
      AND EXISTS (
        SELECT 1 FROM core_teamseasonmembership AS m
        WHERE m.season_id = s.id AND m.team_id = g.away_team_id AND m.is_d1
      )
  ), player_rows AS (
    SELECT p.*, pl.espn_athlete_id, pl.display_name, g.season_year, g.game_date,
           g.start_time_utc, g.selection_sunday_date, g.forecast_utc, g.home_team_id,
           g.away_team_id, g.home_score, g.away_score, g.period_count, g.source, g.source_game_id,
           CASE WHEN p.team_id = g.home_team_id THEN g.away_team_id
                WHEN p.team_id = g.away_team_id THEN g.home_team_id END AS opponent_id,
           CASE WHEN p.team_id = g.home_team_id THEN g.home_score
                WHEN p.team_id = g.away_team_id THEN g.away_score END AS team_score
    FROM games AS g
    JOIN core_playergamestats AS p ON p.game_id = g.id
    LEFT JOIN core_player AS pl ON pl.id = p.player_id
  )
  SELECT season_year AS season, game_id, game_date, start_time_utc, selection_sunday_date, forecast_utc,
         CASE WHEN season_year = 2020 THEN 'prior_history_only'
              WHEN start_time_utc >= forecast_utc THEN 'post_cutoff'
              WHEN game_date < selection_sunday_date THEN 'before_cutoff_date'
              ELSE 'same_day_time_unverified' END AS cutoff_status,
         CASE WHEN season_year = 2020 THEN NULL
              WHEN start_time_utc >= forecast_utc THEN false
              WHEN game_date < selection_sunday_date THEN true ELSE NULL END AS pre_cutoff,
         source, source_game_id, home_team_id, away_team_id, team_id, opponent_id, team_score, period_count,
         player_id, espn_athlete_id, display_name, starter, did_not_play, minutes, points,
         fg_made, fg_attempted, fg3_made, fg3_attempted, ft_made, ft_attempted,
         rebounds, offensive_rebounds, defensive_rebounds, assists, turnovers, steals, blocks, fouls
  FROM player_rows
  ORDER BY game_date, game_id, player_id
) TO STDOUT WITH (FORMAT csv, HEADER);
ROLLBACK;
