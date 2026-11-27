-- Read-only export; execute only after 05a_macfax_coverage.sql succeeds.
-- psql -X -q -v ON_ERROR_STOP=1 -d macfax -f this_file.sql > phase5_team_games.csv
-- One row per side per preselection D1 game, development only.
BEGIN READ ONLY;
SET LOCAL statement_timeout='15min';
COPY (
WITH games AS (
 SELECT g.id, g.season_year AS season, g.game_date, g.start_time_utc,
        g.home_team_id, g.away_team_id, g.home_score, g.away_score,
        g.neutral_site,g.period_count,g.went_to_ot,s.id AS season_id,s.selection_sunday_date
 FROM core_game g JOIN core_season s ON s.year=g.season_year
 JOIN core_teamseasonmembership mh ON mh.season_id=s.id AND mh.team_id=g.home_team_id AND mh.is_d1
 JOIN core_teamseasonmembership ma ON ma.season_id=s.id AND ma.team_id=g.away_team_id AND ma.is_d1
 WHERE g.season_year BETWEEN 2005 AND 2021 AND g.season_year<>2020 AND g.status='final'
 AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
 AND (g.home_score>0 OR g.away_score>0) AND g.game_date<=s.selection_sunday_date
), events0 AS (
 SELECT g.id AS game_id,e.seq,e.scoring_team_id,e.points,e.home_score,e.away_score,
        g.home_team_id,g.away_team_id,
        LAG(e.scoring_team_id) OVER (PARTITION BY g.id ORDER BY e.seq) AS prev_team,
        SUM(CASE WHEN e.scoring_team_id=g.home_team_id THEN e.points ELSE 0 END) OVER (PARTITION BY g.id ORDER BY e.seq) AS calc_home,
        SUM(CASE WHEN e.scoring_team_id=g.away_team_id THEN e.points ELSE 0 END) OVER (PARTITION BY g.id ORDER BY e.seq) AS calc_away
 FROM games g JOIN core_scoringevent e ON e.game_id=g.id
), events AS (
 SELECT *, SUM(CASE WHEN prev_team IS DISTINCT FROM scoring_team_id THEN 1 ELSE 0 END) OVER (PARTITION BY game_id ORDER BY seq) AS run_id
 FROM events0
), quality AS (
 SELECT game_id,COUNT(*) AS events_n,
        SUM(CASE WHEN scoring_team_id=home_team_id THEN points ELSE 0 END) AS score_h,
        SUM(CASE WHEN scoring_team_id=away_team_id THEN points ELSE 0 END) AS score_a,
        COUNT(*) FILTER (WHERE scoring_team_id NOT IN (home_team_id,away_team_id) OR points NOT BETWEEN 1 AND 3 OR (home_score IS NOT NULL AND home_score<>calc_home) OR (away_score IS NOT NULL AND away_score<>calc_away)) AS bad_events
 FROM events GROUP BY game_id
), runs AS (
 SELECT game_id,scoring_team_id,run_id,SUM(points) AS run_points FROM events GROUP BY game_id,scoring_team_id,run_id
), kills AS (
 SELECT game_id,scoring_team_id,COUNT(*) FILTER (WHERE run_points>=10) AS kills,MAX(run_points) AS max_run
 FROM runs GROUP BY game_id,scoring_team_id
)
SELECT g.season,g.id AS game_id,g.game_date,g.start_time_utc,g.selection_sunday_date,
       side.team_id,side.opp_id,side.is_home,g.neutral_site,tb.home_away AS box_home_away,
       g.period_count,g.went_to_ot,side.pts,side.opp_pts,
       tb.fga,tb.fta,tb.oreb,tb.tov,ob.fga AS opp_fga,ob.fta AS opp_fta,ob.oreb AS opp_oreb,ob.tov AS opp_tov,
       CASE WHEN tb.fga>0 AND ob.fga>0 THEN 0.5*(tb.fga-tb.oreb+tb.tov+0.44*tb.fta+ob.fga-ob.oreb+ob.tov+0.44*ob.fta) END AS possessions,
       tr.adj_em AS team_adj_em,orr.adj_em AS opp_adj_em,orr.rank_adj_em AS opp_rank_adj_em,
       COALESCE(q.events_n,0) AS scoring_events,
       COALESCE(q.events_n>0 AND q.bad_events=0 AND q.score_h=g.home_score AND q.score_a=g.away_score,FALSE) AS scoring_valid,
       CASE WHEN q.events_n>0 AND q.bad_events=0 AND q.score_h=g.home_score AND q.score_a=g.away_score THEN COALESCE(k.kills,0) END AS kill_shots_for,
       CASE WHEN q.events_n>0 AND q.bad_events=0 AND q.score_h=g.home_score AND q.score_a=g.away_score THEN COALESCE(ko.kills,0) END AS kill_shots_against,
       CASE WHEN q.events_n>0 AND q.bad_events=0 AND q.score_h=g.home_score AND q.score_a=g.away_score THEN COALESCE(k.max_run,0) END AS max_run_for,
       CASE WHEN q.events_n>0 AND q.bad_events=0 AND q.score_h=g.home_score AND q.score_a=g.away_score THEN COALESCE(ko.max_run,0) END AS max_run_against
FROM games g CROSS JOIN LATERAL (VALUES (g.home_team_id,g.away_team_id,TRUE,g.home_score,g.away_score),(g.away_team_id,g.home_team_id,FALSE,g.away_score,g.home_score)) AS side(team_id,opp_id,is_home,pts,opp_pts)
LEFT JOIN core_teamgamestats tb ON tb.game_id=g.id AND tb.team_id=side.team_id
LEFT JOIN core_teamgamestats ob ON ob.game_id=g.id AND ob.team_id=side.opp_id
LEFT JOIN core_teamseasonratings tr ON tr.season_id=g.season_id AND tr.team_id=side.team_id AND tr.is_pre_tournament
LEFT JOIN core_teamseasonratings orr ON orr.season_id=g.season_id AND orr.team_id=side.opp_id AND orr.is_pre_tournament
LEFT JOIN quality q ON q.game_id=g.id
LEFT JOIN kills k ON k.game_id=g.id AND k.scoring_team_id=side.team_id
LEFT JOIN kills ko ON ko.game_id=g.id AND ko.scoring_team_id=side.opp_id
ORDER BY g.season,side.team_id,g.game_date,g.start_time_utc NULLS LAST,g.id
) TO STDOUT WITH (FORMAT CSV,HEADER TRUE);
ROLLBACK;
