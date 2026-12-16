\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='75s';
SET LOCAL lock_timeout='2s';
SET LOCAL TIME ZONE 'UTC';
COPY (
SELECT s.year AS season, mem.team_id, s.selection_sunday_date, mem.is_reclassifying,
       r.computed_at, r.adj_em, r.adj_tempo, r.adj_orb_pct, r.adj_drb_pct, r.adj_opp_tov_pct,
       r.wab,r.sos_rank,r.games_played,r.ap_poll_week6,r.tournament_seed,r.tournament_region,
       CASE WHEN m.total_fta>0 THEN m.total_ftm::float/m.total_fta END AS ft_pct
FROM core_teamseasonmembership mem
JOIN core_season s ON s.id=mem.season_id
LEFT JOIN core_teamseasonratings r ON r.team_id=mem.team_id AND r.season_id=s.id AND r.is_pre_tournament
LEFT JOIN core_teamseasonmetrics m ON m.team_id=mem.team_id AND m.season_id=s.id AND m.is_pre_tournament
WHERE mem.is_d1 AND s.year BETWEEN 2022 AND 2026
  AND EXISTS (
    SELECT 1 FROM core_game g
    JOIN core_teamseasonmembership mo ON mo.season_id=s.id AND mo.is_d1
      AND mo.team_id=CASE WHEN g.home_team_id=mem.team_id THEN g.away_team_id ELSE g.home_team_id END
    WHERE g.season_year=s.year AND mem.team_id IN (g.home_team_id,g.away_team_id)
      AND g.game_date<=s.selection_sunday_date AND g.status='final'
      AND NOT (g.home_score=0 AND g.away_score=0)
)
ORDER BY s.year,mem.team_id
) TO STDOUT WITH (FORMAT CSV,HEADER);
ROLLBACK;
