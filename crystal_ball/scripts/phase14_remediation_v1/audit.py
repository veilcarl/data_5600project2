"""Outcome-free archive lineage, coverage and retrospective difference summaries."""
import subprocess

import numpy as np
import pandas as pd

from sources import DT, EXP, KEY, NAT, OLD, RATING_AUDIT, V3, YEARS, read_projected

REV = "7bcbfd5"
CMD = "backend/ncaa/management/commands"
CHAIN = "backend/data_fixes/2026-11-13_task6d_recompute_all.py"
MACFAX = "/home/spencer/Workspace/macfax"
FAMILIES = {
    "efficiency_and_tempo": ("confirmed_shared_full_season_input", "adj_o; adj_d; adj_em; adj_tempo"),
    "adjusted_four_factors": ("confirmed_shared_full_season_input", "offensive and defensive factor rates"),
    "trapezoid_and_residuals": ("confirmed_transitive_rating_dependency", "inside_trapezoid; raw_under10; game_recent10_change"),
    "strength_of_schedule": ("confirmed_transitive_rating_dependency", "sos_rank"),
    "wins_above_bubble": ("confirmed_normalizer_hca_sigma_and_full_season_opponents", "wab; wab_z"),
    "raw_free_throws_and_games_played": ("inclusive_legacy_date_or_administrative_risk", "ft_pct; games_played"),
    "pq200_and_retention": ("separate_player_boxes_and_identity_vintage_risk", "pq_rotation; pq_cast; pq_depth; pq_dispersion; pq_retained"),
    "ap_and_announced_seed": ("no_rating_path", "ap_poll_week6; ap_ranked; pre_unranked_top2; log_seed; tournament_seed"),
    "announced_bracket": ("topology_only_legacy_learned_features_omitted", "d_em_region_elite; x_em_burden"),
}


def git(*args):
    return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=MACFAX, text=True)


def source_trace():
    run = git("show", f"{REV}:{CHAIN}")
    pre, post = run.split("PRE =", 1)[1].split("WARN_RE", 1)[0], run.split("PRE =", 1)[0]
    assert all(f'"compute_{name}"' in post for name in ("national_averages", "hca", "sigma"))
    assert not any(f'"compute_{name}"' in pre for name in ("national_averages", "hca", "sigma"))
    assert "2005-2026" in run
    for command in ("adjusted_ratings", "adjusted_four_factors", "wab"):
        assert "NationalAverages.objects.get(season=season)" in git("show", f"{REV}:{CMD}/compute_{command}.py")
    wab = git("show", f"{REV}:backend/api/matchup_engine.py").split("def compute_wab_for_team(", 1)[1]
    manager = git("show", f"{REV}:backend/ncaa/models/teams.py")
    assert "opp_ratings = TeamSeasonRatings.objects.get(" in wab
    assert "filter(is_pre_tournament=False)" in manager and "objects = PostTournamentManager()" in manager
    return dict(macfax_rebuild_revision=git("rev-parse", REV).strip(), command_path=CHAIN,
                v3_export_revision="e0fc218", later_neutral_site_change="1aa489c",
                later_sos_cancellation_change="6f56386",
                workbook_dependencies=["post NationalAverages, HCA and sigma run before pre chain",
                                       "pre AdjEM and Four Factors read shared season row",
                                       "SOS reads pre ratings and season shared inputs for separate luck computation",
                                       "WAB opponents use default post-tournament manager in vintage source",
                                       "Trapezoid and residual derive from pre-labeled AdjEM"],
                game_count_proof="Archived total_games minus all final D1 box-side game IDs through the stored date. "
                                 "Counts are scope lower bounds, not a count of post-cutoff paired, usable observations. "
                                 "The audit reads only prior-date scores, and no later game scores.")


def qualify_membership(members, raw_games, source_rows):
    cross = read_projected(EXP / "kaggle/2026/team_crosswalk.csv",
                           ["season", "macfax_team_id", "kaggle_team_id", "status"],
                           {"macfax_team_id": str, "kaggle_team_id": str})
    conf = read_projected(OLD / "kaggle/2026/MTeamConferences.csv", ["Season", "TeamID"], {"TeamID": str})
    conf = conf.rename(columns={"Season": "season", "TeamID": "kaggle_team_id"})
    assert not conf.duplicated(["season", "kaggle_team_id"]).any()
    cross = cross[cross.status.eq("matched")].merge(conf, on=["season", "kaggle_team_id"], validate="one_to_one")
    cross = cross.rename(columns={"macfax_team_id": "team_id"})
    source_rows = source_rows.merge(cross[KEY].assign(independent_season_conference=True), on=KEY,
                                   how="left", validate="one_to_one")
    source_rows["independent_season_conference"] = source_rows.independent_season_conference.eq(True)
    derived = source_rows.membership_source.eq("derived_games")
    keep = ~derived | source_rows.independent_season_conference
    source_rows["admitted_as_d1"] = keep
    source_rows["basis"] = np.select([derived & keep, derived & ~keep, source_rows.membership_source.eq("manual")],
                                    ["independent_same_season_conference_membership",
                                     "excluded_unresolved_schedule_derived_membership",
                                     "archived_membership_ruling"], default="season_specific_espn_d1_membership")
    games = raw_games.copy()
    for r in source_rows.loc[~keep, KEY].itertuples(index=False):
        del members[r.season][r.team_id]
        affected = games.season.eq(r.season)
        for site in ("home", "away"):
            games.loc[affected & games[f"{site}_team_id"].eq(r.team_id), f"d1_{site}"] = False
    assert all(games.loc[games.season.eq(y), "d1_home"].eq(
        games.loc[games.season.eq(y), "home_team_id"].isin(members[y])).all() for y in YEARS)
    return members, games, source_rows


def archive_checks(parts, summaries, national, entrants, games):
    legacy = read_projected(V3, KEY + list(RATING_AUDIT), DT)
    matches = []
    for tag, staged in parts.items():
        paired = legacy.merge(staged, on=KEY, how="left", validate="one_to_one", suffixes=("_v3", "_archive"))
        for y, group in paired.groupby("season"):
            for feature in RATING_AUDIT:
                a, b = group[f"{feature}_v3"], group[f"{feature}_archive"]
                same = np.isclose(a, b, rtol=0, atol=5e-7, equal_nan=True) & group.computed_at.notna()
                matches.append(dict(season=y, archive=tag, feature=feature, expected=len(group), exact=int(same.sum()),
                                    paired=int((a.notna() & b.notna()).sum()),
                                    known_snapshot_rows=group.computed_at.count(),
                                    min_computed_at=group.computed_at.min(),
                                    max_computed_at=group.computed_at.max()))
    match = pd.DataFrame(matches)
    comparison = summaries.merge(national[["season", "normalization_games", *NAT]], on="season",
                                 suffixes=("_archive", "_corrected"), validate="many_to_one")
    comparison["lower_bound_scope_share"] = (comparison.minimum_later_games_in_scope /
                                             comparison.archived_normalizer_distinct_games)
    assert set(comparison.season) == set(YEARS) and len(comparison) == 42
    for col in NAT:
        comparison[f"{col}_corrected_minus_archive"] = comparison[f"{col}_corrected"] - comparison[f"{col}_archive"]
    paired = match[match.feature.eq("adj_em")].assign(archive_parity=lambda d: d.exact.eq(d.expected))
    proof = comparison.groupby("season").minimum_later_games_in_scope.min()
    parity = paired.groupby("season").archive_parity.all()
    actual = games[games.d1_pair & games.reason.eq("verified_administrative")].groupby("season").size()
    late_date = games[games.d1_pair & games.game_date.eq(games.selection_date)].groupby("season").size()
    result = []
    for y in YEARS:
        verified = proof[y] > 0 and parity[y]
        for family, (status, fields) in FAMILIES.items():
            out_status = status if verified or not status.startswith("confirmed") else "unresolved_archive_parity_or_scope"
            result.append(dict(season=y, family=family, predictors=fields, legacy_status=out_status,
                               minimum_later_games_in_shared_scope=int(proof[y]) if status.startswith("confirmed") else None,
                               national_adj_em_archive_parity=bool(parity[y]),
                               verified_administrative_d1_rows=int(actual.get(y, 0)),
                               d1_rows_on_stored_selection_date=int(late_date.get(y, 0)),
                               entrant_count=int(entrants.season.eq(y).sum())))
    return match, comparison, pd.DataFrame(result)


def comparison(old, new, label):
    joined = old.merge(new, on=KEY, how="outer", validate="one_to_one", suffixes=("_old", "_new"))
    comparable = set(old.columns) & set(new.columns) - set(KEY)
    result = []
    for y, g in joined.groupby("season"):
        for feature in sorted(comparable):
            a, b = g[f"{feature}_old"], g[f"{feature}_new"]
            paired = a.notna() & b.notna()
            delta = (b[paired] - a[paired]).abs()
            changed = delta.gt(1e-8)
            rho = a[paired].corr(b[paired], method="spearman") if a[paired].nunique() > 1 and b[paired].nunique() > 1 else None
            result.append(dict(season=y, comparison=label, feature=feature, row_count=len(g),
                               comparable=int(paired.sum()), changed=int(changed.sum()), baseline_missing=int(a.isna().sum()),
                               corrected_missing=int(b.isna().sum()), lost=int((a.notna() & b.isna()).sum()),
                               gained=int((a.isna() & b.notna()).sum()), mean_abs=delta.mean(), median_abs=delta.median(),
                               max_abs=delta.max(), spearman=rho,
                               flags_added=int((a[paired].eq(0) & b[paired].eq(1)).sum()) if feature == "inside_trapezoid" else None,
                               flags_removed=int((a[paired].eq(1) & b[paired].eq(0)).sum()) if feature == "inside_trapezoid" else None))
    return pd.DataFrame(result)


def coverage(predictors):
    rows = []
    for y, d in predictors.groupby("season"):
        for field in predictors.columns.difference(KEY, sort=False):
            s = d[field]
            rows.append(dict(season=y, feature=field, entrants=len(s), available=int(s.count()),
                             missing=int(s.isna().sum()), zero=int(s.eq(0).sum()),
                             encoded_unranked=int(s.eq(26).sum()) if field == "ap_poll_week6" else None))
    return pd.DataFrame(rows)
