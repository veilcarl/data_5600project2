"""Prove archived possessions exposure using only pre-date box metadata and old aggregates."""
import argparse
from collections import defaultdict
import os
from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sources import ARCHIVE, DEFAULT, YEARS, pins, rows, selected


def proof(path):
    year_choices = set(map(str, YEARS))
    season = {r["id"]: (r["year"], r["selection_sunday_date"])
              for r in rows(path, "core_season", ("id", "year", "selection_sunday_date"),
                            selected(("year",), lambda x: x["year"] in year_choices))}
    days = dict(season.values())
    d1 = defaultdict(set)
    for r in rows(path, "core_teamseasonmembership", ("season_id", "team_id"),
                  selected(("season_id", "is_d1"), lambda x: x["season_id"] in season and x["is_d1"] == "t")):
        d1[season[r["season_id"]][0]].add(r["team_id"])

    def before_or_same_date(r):
        y = r["season_year"]
        return y in days and r["game_date"] is not None and r["game_date"] <= days[y] and r["status"] == "final"

    game = {r["id"]: r["season_year"] for r in rows(
        path, "core_game", ("id", "season_year"), selected(("season_year", "game_date", "status"), before_or_same_date))}
    # No points, participants' outcome labels or post-date box fields are decoded.
    fields = ("game_id", "team_id", "opponent_id", "fga", "oreb", "tov", "fta")
    stats = defaultdict(list)
    for r in rows(path, "core_teamgamestats", fields, selected(("game_id",), lambda x: x["game_id"] in game)):
        poss = int(r["fga"]) - int(r["oreb"]) + int(r["tov"]) + .44 * int(r["fta"])
        stats[r["game_id"]].append((r["team_id"], r["opponent_id"], int(r["fga"]), poss))
    liberal_upper = defaultdict(float)
    for game_id, sides in stats.items():
        y = game[game_id]
        for team, opponent, fga, poss in sides:
            if team in d1[y] and opponent in d1[y] and fga > 0:
                # An upper bound even if the archive has more than two candidate box rows:
                # take the largest value among possible opponent rows and ignore negative credit.
                other = [p for t, _, shot, p in sides if t != team and shot > 0]
                if other:
                    liberal_upper[y] += max(0., .5 * (poss + max(other)))
    output = []
    fields = ("season_id", "total_possessions")
    for r in rows(path, "core_nationalaverages", fields,
                  selected(("season_id",), lambda x: x["season_id"] in season)):
        y = season[r["season_id"]][0]
        total = float(r["total_possessions"])
        bound = float(liberal_upper[y])
        output.append(dict(season=int(y), archive=path.name, archived_possession_side_sum=round(total, 3),
                           through_selection_date_upper_bound=round(bound, 3),
                           minimum_later_possession_side_sum=round(total-bound, 3),
                           minimum_later_share=round((total-bound)/total, 8)))
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", type=Path, default=DEFAULT)
    args = parser.parse_args()
    out = args.release.resolve()
    assert out == DEFAULT or DEFAULT in out.parents
    _, _, initial = pins()
    evidence = []
    for label in ("nov19", "nov21"):
        evidence.extend(proof(ARCHIVE[label]))
    df = pd.DataFrame(evidence).sort_values(["archive", "season"])
    assert len(df) == 2 * len(YEARS)
    assert df.minimum_later_possession_side_sum.gt(0).all()
    assert pins()[2] == initial
    os.umask(0o077)
    with (out / "archived_possession_exposure.csv").open("x", encoding="utf8") as dst:
        df.to_csv(dst, index=False, lineterminator="\n")
    print(df.groupby("archive").minimum_later_possession_side_sum.agg(["count", "min", "max", "sum"]).to_string())


if __name__ == "__main__":
    main()
