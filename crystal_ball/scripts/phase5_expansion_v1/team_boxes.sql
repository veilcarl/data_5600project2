\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '75s';
SET LOCAL lock_timeout = '2s';
SET LOCAL search_path = public, pg_catalog;
SET LOCAL TIME ZONE 'UTC';
COPY (
SELECT g.season_year AS season,g.id AS game_id,g.game_date,g.selection_sunday_eligible,
       g.home_team_id,g.away_team_id,g.home_score,g.away_score,g.period_count,g.went_to_ot,g.neutral_site,
       t.team_id,t.opponent_id,t.home_away,t.minutes,t.pts,t.fgm,t.fga,t.fg3m,t.fg3a,t.ftm,t.fta,
       t.oreb,t.dreb,t.ast,t.stl,t.blk,t.tov,t.pf
FROM (
  SELECT g.*,g.game_date<=s.selection_sunday_date AS selection_sunday_eligible
  FROM core_game g JOIN core_season s ON s.year=g.season_year
  WHERE g.season_year=:'season'::int AND (g.season_year=2020 OR g.game_date<=s.selection_sunday_date)
    AND g.status='final' AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL AND (g.home_score>0 OR g.away_score>0)
    AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=g.home_team_id AND m.is_d1)
    AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=g.away_team_id AND m.is_d1)
) g JOIN core_teamgamestats t ON t.game_id=g.id
ORDER BY g.id,t.team_id
) TO STDOUT WITH (FORMAT csv, HEADER);
ROLLBACK;
