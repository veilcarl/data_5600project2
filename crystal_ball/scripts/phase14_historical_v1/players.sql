\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='105s';
SET LOCAL lock_timeout='2s';
SET LOCAL TIME ZONE 'UTC';
COPY (
WITH games AS MATERIALIZED (
 SELECT g.id,g.season_year AS season,g.game_date,g.selection_sunday_date,
        g.home_team_id,g.away_team_id,g.home_score,g.away_score
 FROM (SELECT x.id,x.season_year,x.game_date,s.selection_sunday_date,x.home_team_id,x.away_team_id,x.home_score,x.away_score
       FROM core_game x JOIN core_season s ON s.year=x.season_year
       WHERE s.year BETWEEN 2022 AND 2026 AND x.game_date<=s.selection_sunday_date
       AND x.status='final' AND x.home_score IS NOT NULL AND x.away_score IS NOT NULL
       AND (x.home_score>0 OR x.away_score>0)
       AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=x.home_team_id AND m.is_d1)
       AND EXISTS (SELECT 1 FROM core_teamseasonmembership m WHERE m.season_id=s.id AND m.team_id=x.away_team_id AND m.is_d1)) g
)
SELECT g.season,g.id AS game_id,g.game_date,p.team_id,
       CASE WHEN p.team_id=g.home_team_id THEN g.away_team_id WHEN p.team_id=g.away_team_id THEN g.home_team_id END AS opponent_id,
       CASE WHEN p.team_id=g.home_team_id THEN g.home_score WHEN p.team_id=g.away_team_id THEN g.away_score END AS team_score,
       p.player_id,pl.espn_athlete_id,pl.display_name,pl.created_at AS identity_record_created_at,p.starter,p.did_not_play,
       p.minutes,p.points,p.fg_made,p.fg_attempted,p.fg3_made,p.fg3_attempted,p.ft_made,p.ft_attempted,
       p.rebounds,p.offensive_rebounds,p.defensive_rebounds,p.assists,p.turnovers,p.steals,p.blocks,p.fouls
FROM games g JOIN core_playergamestats p ON p.game_id=g.id
LEFT JOIN core_player pl ON pl.id=p.player_id
ORDER BY g.season,g.game_date,g.id,p.player_id
) TO STDOUT WITH (FORMAT CSV,HEADER);
ROLLBACK;
