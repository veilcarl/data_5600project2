"""Unchanged Phase 5 PQ200 and previous-season retention on scoped box rows."""
from functools import lru_cache

import pandas as pd

from sources import AUDIT, EXP, HIST, KEY, read_projected
from players import IDS, add_duration, derive, load_previous, prep_dev

PLAYER_METRICS = ("pq_cast", "pq_depth", "pq_dispersion", "pq_retained", "pq_rotation")


def scope_from_ratings(sides):
    schedule = sides[["season", "game_id", "team_id", "opp_id", "game_date", "final_points",
                      "period_count", "went_to_ot"]].rename(columns={"final_points": "pts"})
    # Production of PQ retains its existing duration gate, even where ratings can use a regulation fallback.
    return add_duration(schedule)


def donor_2020():
    # The frozen regular-season donor archive stops on March 12, 2020, the NCAA cancellation day.
    empty = pd.DataFrame(columns=["season", "game_id", "team_id", "opp_id", "game_date",
                                  "period_count", "went_to_ot", "pts"])
    d = prep_dev(empty)
    assert set(d.season) == {2020} and d.date.le("2020-03-12").all()
    assert d.final_points.gt(0).all() and not d.duplicated(["game_id", "team_id"]).any()
    return d


def load_fetch():
    player = pd.read_csv(AUDIT / "captures/players.csv.gz", dtype=IDS, low_memory=False)
    team = read_projected(AUDIT / "captures/games.csv.gz",
                          ["season", "game_id", "team_id", "game_date", "opponent_id", "team_box_pts",
                           "fga", "fgm", "fg3m", "fg3a", "ftm", "fta"], IDS)
    team = team[team.fga.notna()].rename(columns={"team_box_pts": "pts"})

    @lru_cache(maxsize=3)
    def get(year):
        if year in HIST:
            return player[player.season.eq(year)].copy(), team[team.season.eq(year)].copy()
        return load_previous(year)

    return get


def replay(scopes, fetch):
    matched = []
    grouped = {y: g for y, g in scopes.groupby("season")}

    def admissible(year):
        player, team = fetch(year)
        relevant = set(grouped[year].game_id)
        p = player[player.game_id.isin(relevant)]
        b = team[team.game_id.isin(relevant)]
        exact = grouped[year][["game_id", "team_id", "opp_id", "date", "final_points"]]
        external = p[["game_id", "team_id", "opponent_id", "game_date", "team_score"]].drop_duplicates()
        reconciliation = exact.merge(external, on=["game_id", "team_id"], how="left", validate="one_to_many",
                                     indicator=True)
        linked = reconciliation._merge.eq("both")
        disagree = linked & (~reconciliation.opp_id.eq(reconciliation.opponent_id) |
                             ~reconciliation.date.eq(reconciliation.game_date) |
                             ~reconciliation.final_points.eq(reconciliation.team_score))
        num = int(disagree.sum())
        matched.append(dict(season=year, eligible_game_sides=len(exact), matched_keys=int(linked.sum()),
                            mismatched_date_participants_or_score=num,
                            eligible_sides_without_player_key=int(reconciliation._merge.eq("left_only").sum())))
        # The existing row gates quarantine each mismatched scope; no provider-ID-only linkage is permitted.
        return p, b

    features, national = derive(scopes, admissible)
    assert not features.duplicated(KEY).any()
    return features, national, pd.DataFrame(matched)
