\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='60s';
SET LOCAL lock_timeout='2s';
SET LOCAL TIME ZONE 'UTC';
COPY (
SELECT g.season_year AS season,g.id AS game_id,g.game_date,s.selection_sunday_date,g.source,
       g.start_time_utc,g.created_at,g.updated_at,
       g.game_date=s.selection_sunday_date AS same_day,
       (g.home_score=0 OR g.away_score=0) AS possible_administrative_zero,
       coalesce(g.raw_json #>> '{header,competitions,0,status,type,name}',
                g.raw_json #>> '{competitions,0,status,type,name}',
                g.raw_json #>> '{status,type,name}') AS provider_status,
       coalesce(g.raw_json #>> '{header,competitions,0,status,type,detail}',
                g.raw_json #>> '{competitions,0,status,type,detail}',
                g.raw_json #>> '{status,type,detail}') AS provider_status_detail
FROM core_game g JOIN core_season s ON s.year=g.season_year
JOIN core_teamseasonmembership hm ON hm.season_id=s.id AND hm.team_id=g.home_team_id AND hm.is_d1
JOIN core_teamseasonmembership am ON am.season_id=s.id AND am.team_id=g.away_team_id AND am.is_d1
WHERE s.year BETWEEN 2022 AND 2026
  AND g.game_date<=s.selection_sunday_date AND g.status='final'
  AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL AND (g.home_score>0 OR g.away_score>0)
  AND (g.game_date=s.selection_sunday_date OR g.home_score=0 OR g.away_score=0)
ORDER BY s.year,g.id
) TO STDOUT WITH (FORMAT CSV,HEADER);
ROLLBACK;
