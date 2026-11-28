\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';
SET LOCAL search_path = public, pg_catalog;
COPY (
  SELECT s.year AS season, r.team_id, r.ap_poll_week6
  FROM core_teamseasonratings AS r
  JOIN core_season AS s ON s.id = r.season_id
  WHERE s.year BETWEEN 2005 AND 2021 AND s.year <> 2020
    AND r.is_pre_tournament AND r.ap_poll_week6 IS NOT NULL
    AND EXISTS (SELECT 1 FROM core_teamseasonmembership AS m
                WHERE m.season_id = s.id AND m.team_id = r.team_id AND m.is_d1)
  ORDER BY s.year, r.team_id
) TO STDOUT WITH (FORMAT csv, HEADER);
ROLLBACK;
