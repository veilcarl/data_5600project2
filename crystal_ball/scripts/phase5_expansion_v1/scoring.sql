\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '90s';
SET LOCAL lock_timeout = '2s';
SET LOCAL search_path = public, pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SELECT jsonb_build_object(
    'season',g.season_year,'game_id',g.id,'date',g.game_date,'source',g.source,
    'source_game_id',g.source_game_id,'home_team_id',g.home_team_id,'away_team_id',g.away_team_id,
    'home_score',g.home_score,'away_score',g.away_score,'period_count',g.period_count,
    'went_to_ot',g.went_to_ot,
    'scoreboard',g.raw_json #> '{_raw,competitions,0,competitors}',
    'home_provider',g.raw_json #> '{home,id}','away_provider',g.raw_json #> '{away,id}',
    'plays',g.raw_json -> 'scoringPlays')
FROM core_game g JOIN core_season s ON g.season_year=s.year
WHERE g.season_year=:'season'::int AND g.game_date<=s.selection_sunday_date AND g.status='final'
  AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL AND (g.home_score>0 OR g.away_score>0)
  AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=g.home_team_id AND m.is_d1)
  AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=g.away_team_id AND m.is_d1)
ORDER BY g.id;
ROLLBACK;
