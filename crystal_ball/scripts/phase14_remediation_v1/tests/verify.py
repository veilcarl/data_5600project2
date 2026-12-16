"""Verify published bytes and run a realistic cutoff positive control."""
import argparse
import json
import os
from pathlib import Path
import resource
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from audit import qualify_membership
from checks import finalist_table
from ratings import build_season
from roster import load_fetch, replay, scope_from_ratings
from sources import (ARCHIVE, DEFAULT, DEV, DT, EXP, HIST, KEY, RETRO, YEARS, capture,
                     exclusions, js, pins, read_projected, sha, static_fields)


def announced_regions():
    frames = []
    for years, path in ((DEV, EXP / "kaggle/2026/bracket_teams.csv"), (HIST, RETRO.parent / "bracket_teams.csv")):
        f = read_projected(path, KEY + ["region", "seed"], DT)
        assert set(f.season) == set(years)
        assert f.groupby("season").region.nunique().eq(4).all()
        assert f.region.notna().all() and not f.duplicated(KEY).any()
        frames.append(f)
    return pd.concat(frames, ignore_index=True)


def regional_elite(table, regions):
    f = table[KEY + ["adj_em", "tournament_seed"]].merge(regions, on=KEY, how="left", validate="one_to_one")
    assert f.seed.eq(f.tournament_seed).all() and f.adj_em.notna().all()
    threshold = f.groupby("season").adj_em.transform(lambda x: np.sort(x.to_numpy())[-10])
    elite = f.adj_em.ge(threshold)
    rivals = elite.groupby([f.season, f.region]).transform("sum") - elite
    return f[KEY].assign(d_em_region_elite=rivals).sort_values(KEY).reset_index(drop=True)


def fixture(games, boxes, diagnostics, fetch, year, cutoff):
    player, team = fetch(year)
    rated_games = set(diagnostics.loc[diagnostics.normalizer_input, "game_id"])
    current_box = game_facts(player, team)
    eligible = rated_games & current_box
    choice = games[games.game_id.isin(eligible)].sort_values("game_id").iloc[[0]].copy()
    old_id = choice.game_id.item()
    game_id = "phase14r-valid-synthetic-control"
    choice["game_id"] = game_id
    side_boxes = boxes[boxes.game_id.eq(old_id)].assign(game_id=game_id).copy()
    p = player[player.game_id.eq(old_id)].assign(game_id=game_id).copy()
    t = team[team.game_id.eq(old_id)].assign(game_id=game_id).copy()
    assert len(side_boxes) == len(t) == 2 and len(p) >= 10
    assert t.pts.sum() == side_boxes.pts.sum() == choice.home_score.item() + choice.away_score.item()
    # Add made FT attempts to the winner and reconcile every mirrored source.
    winner = "home" if choice.home_score.item() > choice.away_score.item() else "away"
    winner_id = choice[f"{winner}_team_id"].item()
    advance = 13
    choice[f"{winner}_score"] += advance
    p.loc[p.team_id.eq(winner_id), "team_score"] += advance
    target = p[p.team_id.eq(winner_id) & p.minutes.gt(0)].index[0]
    p.loc[target, ["points", "ft_made", "ft_attempted"]] += advance
    side_boxes.loc[side_boxes.team_id.eq(winner_id), ["pts", "ftm", "fta"]] += advance
    t.loc[t.team_id.eq(winner_id), ["pts", "ftm", "fta"]] += advance
    assert t.pts.sum() == side_boxes.pts.sum() == p.points.sum()
    assert (2 * t.fgm + t.fg3m + t.ftm).eq(t.pts).all()
    return choice, side_boxes, p, t, game_id


def game_facts(player, team):
    valid = player.groupby(["game_id", "team_id"]).points.sum().rename("total").reset_index()
    valid = valid.merge(team[["game_id", "team_id", "pts"]], on=["game_id", "team_id"], validate="one_to_one")
    return set(valid[valid.total.eq(valid.pts)].groupby("game_id").filter(lambda g: len(g) == 2).game_id)


def check_fixture(contract, regions):
    days, members, g, b, _, _, m = capture(ARCHIVE["nov21"])
    members, g, _ = qualify_membership(members, g, m)
    fixed, _ = static_fields(contract)
    admin, corroborated = exclusions()
    fetch = load_fetch()
    results = {}
    year = 2026
    previous = year - 1
    for y in (previous, year):
        results[y] = build_season(g[g.season.eq(y)], b, members[y], days[y], admin, corroborated, fixed[fixed.season.eq(y)])
    before = scope_from_ratings(results[previous][3])
    base_snap, base_entrant, base_ledger, base_sides, base_diags = results[year]
    newgame, newbox, newplayers, newteam, fake_id = fixture(g, b, base_ledger, fetch, year, days[year])

    def assemble(sides, entrants, load_boxes):
        scope = pd.concat([before, scope_from_ratings(sides)], ignore_index=True)
        pq, national, match = replay(scope, load_boxes)
        return finalist_table(entrants, pq, contract), national, match

    base_table, base_pq, _ = assemble(base_sides, base_entrant, fetch)
    assert base_table.pq_retained.notna().any()
    base_elite = regional_elite(base_table, regions[regions.season.eq(year)])
    rows = {}
    for name, date_offset, status, administrative, changed, reason in (
        ("competitive_final_after_cutoff", 2, "final", False, False, "after_cutoff"),
        ("competitive_final_on_cutoff_date", 0, "final", False, False, "same_stored_date_conservative_exclusion"),
        ("verified_administrative_before_cutoff", -2, "final", True, False, "verified_administrative"),
        ("unplayed_before_cutoff", -2, "scheduled", False, False, "nonfinal_or_unplayed"),
        ("competitive_final_before_cutoff_positive_control", -2, "final", False, True, "eligible"),
    ):
        day = (pd.Timestamp(days[year]) + pd.Timedelta(days=date_offset)).date().isoformat()
        x = pd.concat([g[g.season.eq(year)], newgame.assign(game_date=day, status=status)], ignore_index=True)
        bx = pd.concat([b, newbox], ignore_index=True)
        add_admin = admin | {(year, fake_id)} if administrative else admin
        snap, entrant, ledger, sides, diag = build_season(x, bx, members[year], days[year], add_admin, corroborated,
                                                        fixed[fixed.season.eq(year)])

        def inject(y):
            p, t = fetch(y)
            if y == year:
                p = pd.concat([p, newplayers.assign(game_date=day)], ignore_index=True)
                t = pd.concat([t, newteam.assign(game_date=day)], ignore_index=True)
            return p, t

        table, production, match = assemble(sides, entrant, inject)
        regional = regional_elite(table, regions[regions.season.eq(year)])
        row = ledger[ledger.game_id.eq(fake_id)]
        assert row.reason.item() == reason and row.normalizer_input.item() == changed
        assert diag["normalization_games"] == base_diags["normalization_games"] + int(changed)
        equal_table = table.equals(base_table)
        if changed:
            assert not snap.adj_em.equals(base_snap.adj_em)
            assert not equal_table and not base_table.pq_rotation.equals(table.pq_rotation)
            assert not production.equals(base_pq)
            now = match[match.season.eq(year)]
            assert now.mismatched_date_participants_or_score.item() == 0
        else:
            pd.testing.assert_frame_equal(snap, base_snap, check_exact=True)
            pd.testing.assert_frame_equal(table, base_table, check_exact=True)
            pd.testing.assert_frame_equal(production, base_pq, check_exact=True)
            pd.testing.assert_frame_equal(regional, base_elite, check_exact=True)
        rows[name] = dict(passed=True, accepted_into_normalizer=bool(row.normalizer_input.item()),
                          full_static_predictor_values_changed=not equal_table, reason=reason)
    return rows


def verify_outputs(release, contract):
    manifest = js(release / "verification_manifest.json")
    for name, digest in manifest["artifact_sha256"].items():
        assert sha(release / name) == digest, name
    assert manifest["input_sha256"] == pins()[2]
    d = pd.read_csv(release / "development_predictors.csv", dtype=DT)
    h = pd.read_csv(release / "historical_predictor_candidates.csv", dtype=DT)
    expected = KEY + list(contract["predictor_columns"])
    assert list(d.columns) == list(h.columns) == expected
    assert d.shape == (1070, 23) and h.shape == (340, 23)
    assert set(d.season) == set(DEV) and set(h.season) == set(HIST)
    for t in (d, h):
        assert not t.duplicated(KEY).any()
        assert t.groupby("season").size().to_dict() == {y: 65 if y <= 2010 else 68 for y in set(t.season)}
    ledger = pd.read_csv(release / "game_eligibility.csv.gz", dtype=DT)
    normalizer = ledger[ledger.normalizer_input]
    assert normalizer.game_date.lt(normalizer.selection_date).all() and normalizer.reason.eq("eligible").all()
    assert normalizer.status.eq("final").all() and normalizer.d1_pair.all()
    priors = pd.read_csv(release / "national_normalizers.csv")
    assert set(priors.season) == set(YEARS)
    assert priors.set_index("season").normalization_games.eq(normalizer.groupby("season").size()).all()
    assert priors.efficiency_last_change.lt(.001).all() and priors.four_factor_last_change.lt(.01).all()
    assert ledger[ledger.reason.eq("verified_administrative")].normalizer_input.eq(False).all()
    return pd.concat([d, h], ignore_index=True), len(normalizer), len(manifest["artifact_sha256"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--release", type=Path, default=DEFAULT)
    args = p.parse_args()
    release = args.release.resolve()
    assert release == DEFAULT or DEFAULT in release.parents
    started = time.monotonic()
    contract, _, before = pins()
    table, game_count, files = verify_outputs(release, contract)
    regions = announced_regions()
    side = regional_elite(table, regions)
    assert len(side) == len(table) and side.d_em_region_elite.between(0, 17).all()
    # Verify the pure Phase 6 count using a second, direct per-entrant definition.
    q = table[KEY + ["adj_em"]].merge(regions[KEY + ["region"]], on=KEY, validate="one_to_one")
    refs = {}
    for y, df in q.groupby("season"):
        top = sorted(df.adj_em, reverse=True)[9]
        for r in df.itertuples(index=False):
            refs[(y, r.team_id)] = int((df.region.eq(r.region) & df.team_id.ne(r.team_id) & df.adj_em.ge(top)).sum())
    assert all(r.d_em_region_elite == refs[(r.season, r.team_id)] for r in side.itertuples(index=False))
    tests = check_fixture(contract, regions)
    assert pins()[2] == before
    os.umask(0o077)
    with (release / "deterministic_bracket_predictors.csv").open("x", encoding="utf8") as handle:
        side.to_csv(handle, index=False, lineterminator="\n")
    result = dict(passed=True, frozen_inputs_unchanged=True, verified_initial_artifact_hashes=files,
                  verified_normalizer_games=game_count, topology_regions_crosschecked=len(side),
                  static_predictor_schemas_match=True, deterministic_path_feature="d_em_region_elite",
                  evaluation_and_learned_bracket_features_generated=False, cases=tests,
                  main_manifest_sha256=sha(release / "verification_manifest.json"),
                  sidecar_sha256=sha(release / "deterministic_bracket_predictors.csv"),
                  verification_script_sha256=sha(Path(__file__)),
                  seconds=round(time.monotonic() - started, 3),
                  maximum_resident_memory_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2))
    with (release / "independent_validation.json").open("x", encoding="utf8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
