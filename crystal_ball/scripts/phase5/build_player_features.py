"""Reconcile season export against historical inputs and prepare fixed box-production inputs."""
import collections

import pandas as pd

from common import CB, ROOT, RAW, RESULTS, DEVELOPMENT, digest, is_true, publish, write_csv, write_json
from export_player_boxes import DEST

KEY = ["season", "game_id", "player_id"]
SIDE = ["season", "game_id", "team_id"]
STATS = ["fg_made", "fg_attempted", "fg3_made", "fg3_attempted", "ft_made", "ft_attempted",
         "rebounds", "offensive_rebounds", "defensive_rebounds", "assists", "turnovers", "steals", "blocks", "fouls"]


def read(path, **kwargs):
    return pd.read_csv(path, dtype={"season": "int64", "team_id": "string", "player_id": "string",
                                   "game_id": "string", "espn_athlete_id": "string"}, **kwargs)


def check_stats(frame):
    return (~frame[STATS + ["points", "minutes"]].isna().any(axis=1)
            & (frame[STATS + ["points", "minutes"]] >= 0).all(axis=1)
            & frame["fg_made"].le(frame["fg_attempted"])
            & frame["fg3_made"].le(frame["fg3_attempted"])
            & frame["fg3_made"].le(frame["fg_made"])
            & frame["fg3_attempted"].le(frame["fg_attempted"])
            & frame["fg_made"].sub(frame["fg3_made"]).le(frame["fg_attempted"].sub(frame["fg3_attempted"]))
            & frame["ft_made"].le(frame["ft_attempted"])
            & frame["rebounds"].eq(frame["offensive_rebounds"] + frame["defensive_rebounds"])
            & frame["points"].eq(2 * frame["fg_made"] + frame["fg3_made"] + frame["ft_made"])
            & ~(frame["dnp_flag"] & frame[STATS + ["points", "minutes"]].gt(0).any(axis=1)))


def scan_season(year, player, legacy, games, game_sides):
    if player.duplicated(KEY).any() or legacy.duplicated(KEY).any():
        raise ValueError(f"Duplicate player game key in season {year}")
    match = player.merge(legacy[KEY + ["team_id", "minutes", "points"]], on=KEY, suffixes=("", "_legacy"),
                         how="outer", indicator=True, validate="one_to_one")
    overlaps = match[match["_merge"].eq("both")]
    diff = (overlaps["team_id"].fillna("").ne(overlaps["team_id_legacy"].fillna(""))
            | overlaps["minutes"].sub(overlaps["minutes_legacy"]).abs().gt(0.001)
            | overlaps["points"].ne(overlaps["points_legacy"]))
    player["starter_flag"] = player["starter"].map(is_true)
    player["dnp_flag"] = player["did_not_play"].map(is_true)
    player["stat_ok"] = check_stats(player)
    player["side_ok"] = player["opponent_id"].notna()
    player["id_ok"] = player["espn_athlete_id"].notna() & player["display_name"].notna()
    player["box_nonstarter_points"] = player["points"].where(~player["starter_flag"] & ~player["dnp_flag"], 0)
    player["production_numerator"] = (
        player["points"] + player["rebounds"] + player["assists"] + player["steals"] + player["blocks"]
        - (player["fg_attempted"] - player["fg_made"]) - (player["ft_attempted"] - player["ft_made"])
        - player["turnovers"]
    )
    named = player[player["side_ok"]]
    sides = named.groupby(SIDE, as_index=False).agg(
        minutes=("minutes", "sum"), points=("points", "sum"), starters=("starter_flag", "sum"),
        all_stat_ok=("stat_ok", "all"), all_id_ok=("id_ok", "all"), fga=("fg_attempted", "sum"),
        fta=("ft_attempted", "sum"), cutoff_status=("cutoff_status", "first"),
        final_score=("team_score", "first"),
    )
    validated = games.merge(sides, on=SIDE, how="outer", validate="one_to_one", indicator=True)
    validated = validated.merge(game_sides, on=SIDE, how="left", validate="one_to_one")
    validated["minute_closed"] = validated["minutes"].sub(200 + 25 * (validated["periods"] - 2)).abs().le(5)
    validated["point_closed"] = validated["points"].eq(validated["final_score"])
    validated["team_box_present"] = validated["team_fga"].gt(0) & validated["team_fta"].notna()
    validated["attempt_closed"] = validated["team_box_present"] & validated["fga"].eq(validated["team_fga"]) & validated["fta"].eq(validated["team_fta"])
    validated["eligible_side"] = (validated["minute_closed"] & validated["point_closed"]
                                  & validated["attempt_closed"] & validated["starters"].eq(5)
                                  & validated["all_stat_ok"].eq(True) & validated["all_id_ok"].eq(True)
                                  & validated["cutoff_status"].eq("before_cutoff_date"))
    records = named.merge(validated[SIDE + ["eligible_side"]], on=SIDE, how="left", validate="many_to_one")
    usable = records[(records["eligible_side"]) & (~records["dnp_flag"])].copy()
    measured = usable.groupby(["season", "team_id", "player_id"], as_index=False).agg(
        espn_athlete_id=("espn_athlete_id", "first"), games=("game_id", "nunique"), starts=("starter_flag", "sum"),
        minutes=("minutes", "sum"), points=("points", "sum"), nonstarter_points=("box_nonstarter_points", "sum"),
        production_numerator=("production_numerator", "sum"), fga=("fg_attempted", "sum"), fta=("ft_attempted", "sum"))
    measured = measured[measured["minutes"].gt(0)].copy()
    measured["fixed_box_production_per_40"] = 40 * measured["production_numerator"] / measured["minutes"]
    shot_equiv = 2 * (measured["fga"] + 0.475 * measured["fta"])
    measured["true_shooting_proxy"] = measured["points"] / shot_equiv.where(shot_equiv.gt(0))
    appearances = named[named["minutes"].gt(0)]
    history = appearances.groupby("player_id")["team_id"].agg(lambda s: "|".join(sorted(set(s)))).to_dict()
    metrics = dict(
        season=year, player_rows=len(player), distinct_players=int(player.player_id.nunique()),
        legacy_rows=len(legacy), legacy_matched=len(overlaps), legacy_disagree=int(diff.sum()),
        export_only=int(match["_merge"].eq("left_only").sum()), legacy_only=int(match["_merge"].eq("right_only").sum()),
        missing_player_identity=int((~player["id_ok"]).sum()), unresolved_side=int((~player["side_ok"]).sum()),
        row_stats_failed=int((~player["stat_ok"]).sum()),
        legacy_team_sides=len(games), sides_with_players=len(sides),
        missing_player_sides=int(validated["_merge"].eq("left_only").sum()),
        player_side_not_in_legacy=int(validated["_merge"].eq("right_only").sum()),
        minute_closed_sides=int(validated["minute_closed"].sum()),
        point_closed_sides=int(validated["point_closed"].sum()),
        exactly_five_starters=int(validated["starters"].eq(5).sum()),
        sides_with_team_attempts=int(validated["team_box_present"].sum()),
        player_attempt_closed_sides=int(validated["attempt_closed"].sum()),
        player_rows_ambiguous_same_day=int(player["cutoff_status"].eq("same_day_time_unverified").sum()),
        player_rows_at_or_after_cutoff=int(player["cutoff_status"].eq("post_cutoff").sum()),
        eligible_production_sides=int(validated["eligible_side"].sum()), production_player_team_rows=len(measured),
    )
    return metrics, measured, history


def main():
    players_path = ROOT / "data/raw/roster_player_games.csv"
    sides_path = ROOT / "data/raw/roster_team_games.csv"
    phase_games_path = CB / "data/raw/phase5_team_games.csv"
    legacy_fields = KEY + ["team_id", "minutes", "points", "pre_cutoff"]
    legacy = read(players_path, usecols=legacy_fields)
    legacy = legacy[legacy["season"].between(2005, 2021)]
    sides = read(sides_path, usecols=SIDE + ["pre_cutoff", "periods"])
    sides = sides[sides["season"].between(2005, 2021)]
    team_boxes = read(phase_games_path, usecols=SIDE + ["fga", "fta"]).rename(columns={"fga": "team_fga", "fta": "team_fta"})
    results, prev = [], None
    for year in range(2005, 2022):
        player = read(DEST / f"{year}.csv.gz")
        old = legacy[legacy["season"].eq(year)]
        sides_year = sides[sides["season"].eq(year)]
        if year != 2020:
            old = old[old["pre_cutoff"].map(is_true)]
            sides_year = sides_year[sides_year["pre_cutoff"].map(is_true)]
        box_year = team_boxes[team_boxes["season"].eq(year)]
        metrics, player_season, histories = scan_season(year, player, old, sides_year, box_year)
        if year in DEVELOPMENT:
            player_season["prior_observed_team_ids"] = player_season["player_id"].map(prev or {})
            player_season["prior_history_status"] = "prior_season_unavailable" if prev is None else "no_observed_prior_player"
            matched = player_season["prior_observed_team_ids"].notna()
            player_season.loc[matched, "prior_history_status"] = "observed_prior_player"
            publish(RAW / f"processed/player_box_inputs/{year}.csv",
                    player_season.to_csv(index=False, lineterminator="\n").encode())
        prev = histories
        results.append(metrics)
        print(year, metrics["player_rows"], metrics["eligible_production_sides"], flush=True)
    write_csv(RESULTS / "player_box_coverage.csv", results)
    write_json(RESULTS / "player_box_manifest.json",
               dict(production_formula="40*(PTS+REB+AST+STL+BLK-(FGA-FGM)-(FTA-FTM)-TOV)/MIN",
                    production_source="fixed box production, with no fitted parameters",
                    old_player_sha256=digest(players_path), old_team_sides_sha256=digest(sides_path),
                    team_box_export_sha256=digest(phase_games_path),
                    raw_batches=[dict(season=y, sha256=digest(DEST / f"{y}.csv.gz")) for y in range(2005, 2022)]))


if __name__ == "__main__":
    main()
