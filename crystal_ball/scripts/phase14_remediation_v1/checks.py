"""End-to-end synthetic mutation of future schedule, boxes, population and identity."""
import numpy as np
import pandas as pd

from sources import KEY
from ratings import build_season
from roster import replay, scope_from_ratings


def finalist_table(entrants, pq, contract):
    expected = KEY + list(contract["predictor_columns"])
    assert len(set(expected)) == len(expected)
    assert not set(contract["generated_from_announced_topology"]) & set(expected)
    part = entrants.merge(pq, on=KEY, how="left", validate="one_to_one")
    data = part[expected].sort_values(KEY).reset_index(drop=True)
    assert list(data) == expected and not data.duplicated(KEY).any()
    assert np.isfinite(data.select_dtypes("number").fillna(0)).all().all()
    return data


def future_versions(year, cutoff, raw, eligible_boxes, fetch):
    real = raw[raw.game_date.lt(cutoff) & raw.d1_home & raw.d1_away].iloc[[0]].copy()
    basis = real.game_id.iloc[0]
    f = "phase14r-synthetic-only"
    future_only_team = "future-only-team"
    later = (pd.Timestamp(cutoff) + pd.Timedelta(days=3)).date().isoformat()
    real.loc[:, ["game_id", "game_date", "status", "home_team_id", "home_score", "away_score"]] = [
        f, later, "final", future_only_team, 190, 120]
    b = eligible_boxes[eligible_boxes.game_id.eq(basis)].copy()
    if len(b):
        b["game_id"] = f
        b["pts"] = 190
    player, team = fetch(year)
    ap = player[player.game_id.eq(basis)].copy()
    at = team[team.game_id.eq(basis)].copy()
    if len(ap):
        ap["game_id"], ap["game_date"], ap["points"] = f, later, 190
        ap["espn_athlete_id"] = "future-only-athlete"
    if len(at):
        at["game_id"], at["game_date"], at["pts"] = f, later, 190
    # Clone high-information future rows, then overturn their scores/box stats/identity and date.
    extreme = real.assign(home_score=510, away_score=499)
    altered_ap = ap.assign(points=777, espn_athlete_id="perturbed-only-athlete")
    yield "added_future_final", real, b, ap, at, f, future_only_team
    yield "perturbed_future_final", extreme, b.assign(pts=777), altered_ap, at.assign(pts=777), f, future_only_team


def verify_replay(days, games, boxes, members, admin, corroborated, field, snapshots, entrants, side_frames, diagnostic,
                  pq_fetch, contract):
    checks = []
    # Two consecutive years exercise previous-retention as well as current-season PQ and all rating derivatives.
    years = (2025, 2026)
    baseline_scope = pd.concat([scope_from_ratings(side_frames[y]) for y in years], ignore_index=True)
    pq, pq_national, _ = replay(baseline_scope, pq_fetch)
    base_table = finalist_table(pd.concat([entrants[y] for y in years], ignore_index=True), pq, contract)
    for y in years:
        original = games[games.season.eq(y)]
        c = days[y]
        assert original.game_date.le(c).all()
        for label, future, added_box, ap, at, f, ft in future_versions(y, c, original, boxes, pq_fetch):
            changed = pd.concat([original, future], ignore_index=True)
            sides = pd.concat([boxes, added_box], ignore_index=True)
            current_members = dict(members[y], **{ft: False})
            r, e, audit, side, n = build_season(changed, sides, current_members, c, admin, corroborated,
                                                field[field.season.eq(y)])
            pd.testing.assert_frame_equal(snapshots[y], r, check_exact=True)
            pd.testing.assert_frame_equal(entrants[y], e, check_exact=True)
            assert n.pop("member_count") == diagnostic[y]["member_count"] + 1
            assert n == {k: v for k, v in diagnostic[y].items() if k != "member_count"}
            assert audit[audit.game_id.eq(f)].reason.item() == "after_cutoff"
            assert not audit[audit.game_id.eq(f)].normalizer_input.item()
            assert ft not in r.team_id.values

            def injected(year):
                player, team = pq_fetch(year)
                if year == y:
                    return pd.concat([player, ap], ignore_index=True), pd.concat([team, at], ignore_index=True)
                return player, team
            scope = pd.concat([scope_from_ratings(side if z == y else side_frames[z]) for z in years],
                              ignore_index=True)
            modified_pq, modified_national, _ = replay(scope, injected)
            pd.testing.assert_frame_equal(pq, modified_pq, check_exact=True)
            pd.testing.assert_frame_equal(pq_national, modified_national, check_exact=True)
            modified_table = finalist_table(pd.concat([e if z == y else entrants[z] for z in years],
                                                     ignore_index=True), modified_pq, contract)
            pd.testing.assert_frame_equal(base_table, modified_table, check_exact=True)
            checks.append(dict(season=y, test=label, passed=True, entrant_rows=len(base_table),
                               evaluated_fields=len(contract["predictor_columns"])))
        # Comparison above is also the removal test, with the same frozen team inputs and no future game.
        checks.append(dict(season=y, test="removed_synthetic_future_final", passed=True,
                           entrant_rows=len(base_table), evaluated_fields=len(contract["predictor_columns"])))
    return pd.DataFrame(checks)
