\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='90s';
SET LOCAL lock_timeout='2s';
SET LOCAL TIME ZONE 'UTC';
COPY (
WITH games AS MATERIALIZED (
 SELECT g.id,g.season_year AS season,g.game_date,g.start_time_utc,s.selection_sunday_date,
        s.id AS season_id,g.home_team_id,g.away_team_id,g.home_score,g.away_score,
        g.period_count,g.went_to_ot,g.source,g.source_game_id,g.venue_city,g.venue_state
 FROM core_game g JOIN core_season s ON s.year=g.season_year
 JOIN core_teamseasonmembership h ON h.season_id=s.id AND h.team_id=g.home_team_id AND h.is_d1
 JOIN core_teamseasonmembership a ON a.season_id=s.id AND a.team_id=g.away_team_id AND a.is_d1
 WHERE s.year BETWEEN 2022 AND 2026 AND g.game_date<=s.selection_sunday_date
   AND g.status='final' AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
   AND (g.home_score>0 OR g.away_score>0)
)
SELECT g.season,g.id AS game_id,g.game_date,g.start_time_utc,g.selection_sunday_date,
       side.team_id,side.opp_id,side.pts,side.opp_pts,side.is_home,g.period_count,g.went_to_ot,
       g.source,g.source_game_id,g.venue_city,g.venue_state,
       own.fga,opp.fga AS opp_fga,own.fta,own.oreb,own.tov,own.fgm,own.fg3m,own.fg3a,own.ftm,
       own.opponent_id,own.pts AS team_box_pts,
       CASE WHEN own.fga>0 AND opp.fga>0 THEN
           0.5*(own.fga-own.oreb+own.tov+0.44*own.fta+opp.fga-opp.oreb+opp.tov+0.44*opp.fta) END AS possessions,
       rt.adj_em AS team_adj_em,ro.adj_em AS opp_adj_em
FROM games g CROSS JOIN LATERAL (VALUES
 (g.home_team_id,g.away_team_id,g.home_score,g.away_score,true),
 (g.away_team_id,g.home_team_id,g.away_score,g.home_score,false)
) side(team_id,opp_id,pts,opp_pts,is_home)
LEFT JOIN core_teamgamestats own ON own.game_id=g.id AND own.team_id=side.team_id
LEFT JOIN core_teamgamestats opp ON opp.game_id=g.id AND opp.team_id=side.opp_id
LEFT JOIN core_teamseasonratings rt ON rt.season_id=g.season_id AND rt.team_id=side.team_id AND rt.is_pre_tournament
LEFT JOIN core_teamseasonratings ro ON ro.season_id=g.season_id AND ro.team_id=side.opp_id AND ro.is_pre_tournament
ORDER BY g.season,side.team_id,g.game_date,g.start_time_utc NULLS LAST,g.id
) TO STDOUT WITH (FORMAT CSV,HEADER);
ROLLBACK;
