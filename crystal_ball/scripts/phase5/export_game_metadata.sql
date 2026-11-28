\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '90s';
SET LOCAL lock_timeout = '2s';
SET LOCAL search_path = public, pg_catalog;
SET LOCAL TIME ZONE 'UTC';
-- Export indicators and join keys, never full scoring payloads.
COPY (
  SELECT g.id AS game_id, g.season_year AS season, g.game_date, g.start_time_utc,
         s.selection_sunday_date, g.source, g.source_game_id,
         g.home_team_id, g.away_team_id, g.home_score, g.away_score,
         CASE WHEN jsonb_typeof(g.raw_json -> 'scoringPlays') = 'array'
              THEN jsonb_array_length(g.raw_json -> 'scoringPlays') ELSE 0 END AS scoring_play_rows,
         CASE WHEN jsonb_typeof(g.raw_json -> 'playByPlay') = 'array'
              THEN jsonb_array_length(g.raw_json -> 'playByPlay') ELSE 0 END AS play_by_play_rows,
         CASE WHEN jsonb_typeof(g.raw_json -> 'plays') = 'array'
              THEN jsonb_array_length(g.raw_json -> 'plays') ELSE 0 END AS plays_rows,
         CASE WHEN jsonb_typeof(g.raw_json #> '{_raw,plays}') = 'array'
              THEN jsonb_array_length(g.raw_json #> '{_raw,plays}') ELSE 0 END AS scoreboard_plays_rows,
         EXISTS (SELECT 1 FROM core_scoringevent AS e WHERE e.game_id = g.id) AS normalized_scoring_events,
         (g.raw_json ?| array['endTime','endDate','endTimeUtc','completedAt','completionTime','finalAt']
           OR (g.raw_json -> '_raw') ?| array['endTime','endDate','endTimeUtc','completedAt','completionTime','finalAt']
           OR (g.raw_json #> '{_raw,competitions,0}') ?|
                array['endTime','endDate','endTimeUtc','completedAt','completionTime','finalAt']) IS TRUE
              AS possible_completion_field
  FROM core_game AS g
  JOIN core_season AS s ON s.year = g.season_year
  WHERE g.season_year BETWEEN 2005 AND 2021 AND g.season_year <> 2020
    AND g.game_date <= s.selection_sunday_date AND g.status = 'final'
    AND g.home_score IS NOT NULL AND g.away_score IS NOT NULL
    AND (g.home_score > 0 OR g.away_score > 0)
    AND EXISTS (
        SELECT 1 FROM core_teamseasonmembership AS m
        WHERE m.season_id = s.id AND m.team_id = g.home_team_id AND m.is_d1
    )
    AND EXISTS (
        SELECT 1 FROM core_teamseasonmembership AS m
        WHERE m.season_id = s.id AND m.team_id = g.away_team_id AND m.is_d1
    )
  ORDER BY g.season_year, g.id
) TO STDOUT WITH (FORMAT csv, HEADER);
ROLLBACK;
