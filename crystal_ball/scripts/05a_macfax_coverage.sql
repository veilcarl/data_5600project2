-- READ ONLY. Run via psql -X -v ON_ERROR_STOP=1 -d macfax -f this_file.sql
-- Development-only coverage; no tournament outcomes. Schema reflects inspected repos.
\pset pager off
\pset format csv
\pset footer off
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5min';
\echo === Schema inventory ===
SELECT table_name, column_name, data_type
FROM information_schema.columns
WHERE table_schema='public' AND (table_name IN ('core_game','core_teamgamestats','core_scoringevent','core_playergamestats','core_missingplayergamestats','core_playergamestint','core_playerseasonstats','core_teamseasonstats','core_teamseasonratings','core_teamseasonmetrics','core_player','core_season') OR table_name ~* '(coach|roster|poll|bracket)')
ORDER BY table_name, ordinal_position;
\echo === Preselection D1 game coverage ===
WITH games AS (
 SELECT g.id,g.season_year AS season,g.home_team_id,g.away_team_id,g.home_score,g.away_score,g.period_count
 FROM core_game g JOIN core_season s ON s.year=g.season_year
 JOIN core_teamseasonmembership mh ON mh.season_id=s.id AND mh.team_id=g.home_team_id AND mh.is_d1
 JOIN core_teamseasonmembership ma ON ma.season_id=s.id AND ma.team_id=g.away_team_id AND ma.is_d1
 WHERE g.season_year BETWEEN 2005 AND 2021 AND g.season_year<>2020
 AND g.status='final' AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
 AND (g.home_score>0 OR g.away_score>0) AND g.game_date<=s.selection_sunday_date
), scoring AS (
 SELECT g.id,COUNT(e.id) AS events,
 COALESCE(SUM(e.points) FILTER (WHERE e.scoring_team_id=g.home_team_id),0) AS home_points,
 COALESCE(SUM(e.points) FILTER (WHERE e.scoring_team_id=g.away_team_id),0) AS away_points,
 COUNT(e.id) FILTER (WHERE e.scoring_team_id NOT IN (g.home_team_id,g.away_team_id) OR e.points NOT BETWEEN 1 AND 3) AS bad_events
 FROM games g LEFT JOIN core_scoringevent e ON e.game_id=g.id GROUP BY g.id
), box AS (
 SELECT g.id,COUNT(b.id) FILTER (WHERE b.team_id IN (g.home_team_id,g.away_team_id) AND b.fga>0) AS valid_boxes
 FROM games g LEFT JOIN core_teamgamestats b ON b.game_id=g.id GROUP BY g.id
), players AS (
 SELECT g.id,COUNT(DISTINCT p.team_id) FILTER (WHERE p.team_id IN (g.home_team_id,g.away_team_id) AND p.minutes>0) AS player_sides
 FROM games g LEFT JOIN core_playergamestats p ON p.game_id=g.id GROUP BY g.id
), stints AS (
 SELECT g.id,COUNT(DISTINCT p.team_id) FILTER (WHERE p.team_id IN (g.home_team_id,g.away_team_id)) AS stint_sides
 FROM games g LEFT JOIN core_playergamestint p ON p.game_id=g.id GROUP BY g.id
)
SELECT g.season,COUNT(*) AS d1_games,COUNT(*) FILTER(WHERE g.period_count>=2) AS known_period_games,
 COUNT(*) FILTER(WHERE sc.events>0) AS scoring_event_games,
 COUNT(*) FILTER(WHERE sc.events>0 AND sc.bad_events=0 AND sc.home_points=g.home_score AND sc.away_points=g.away_score) AS score_closed_games,
 COUNT(*) FILTER(WHERE b.valid_boxes=2) AS two_box_games,
 COUNT(*) FILTER(WHERE p.player_sides=2) AS two_player_sides_games,
 COUNT(*) FILTER(WHERE st.stint_sides=2) AS two_stint_sides_games
FROM games g JOIN scoring sc ON sc.id=g.id JOIN box b ON b.id=g.id JOIN players p ON p.id=g.id JOIN stints st ON st.id=g.id
GROUP BY g.season ORDER BY g.season;
\echo === Seeded teams preselection snapshot coverage ===
SELECT s.year AS season, COUNT(*) AS seeded_teams,
 COUNT(m.id) AS metrics_rows, COUNT(m.id) FILTER(WHERE m.kill_shots_for<>0 OR m.kill_shots_against<>0) AS nonzero_stored_kill_shot_rows,
 COUNT(r.tournament_region) FILTER (WHERE NULLIF(TRIM(r.tournament_region),'') IS NOT NULL) AS region_rows,
 COUNT(r.ap_poll_week6) AS ranked_week6_rows,
 COUNT(ts.id) AS season_stats_rows,COUNT(ts.id) FILTER(WHERE ts.is_first_year_coach) AS true_first_year_flags
FROM core_teamseasonratings r JOIN core_season s ON s.id=r.season_id
LEFT JOIN core_teamseasonmetrics m ON m.season_id=r.season_id AND m.team_id=r.team_id AND m.is_pre_tournament
LEFT JOIN core_teamseasonstats ts ON ts.season_id=r.season_id AND ts.team_id=r.team_id
WHERE r.is_pre_tournament AND r.tournament_seed IS NOT NULL AND s.year BETWEEN 2005 AND 2021 AND s.year<>2020
GROUP BY s.year ORDER BY s.year;
\echo === Stored BPR provenance (NOT selection snapshots) ===
SELECT s.year AS season,COALESCE(p.bpr_source,'NULL') AS bpr_source,COALESCE(p.bpr_model_version,'NULL') AS model_version,
 COUNT(*) AS player_rows,COUNT(p.bpr) AS rated_rows,COUNT(p.box_bpr) AS box_rated_rows
FROM core_playerseasonstats p JOIN core_season s ON s.id=p.season_id
WHERE s.year BETWEEN 2005 AND 2021 AND s.year<>2020
GROUP BY s.year,p.bpr_source,p.bpr_model_version ORDER BY s.year,p.bpr_source,p.bpr_model_version;
ROLLBACK;
