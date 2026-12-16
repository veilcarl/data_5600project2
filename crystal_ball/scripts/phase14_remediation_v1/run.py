"""Build an isolated predictor-only Phase 14R research snapshot and verify its sources."""
import argparse
import gzip
import json
import os
from pathlib import Path
import resource
import sys
import time

import pandas as pd

from sources import (ARCHIVE, CB, DEFAULT, DEV, DT, EXP, HIST, KEY, ROOT, V3, YEARS,
                     capture, exclusions, flag, git_snapshot, pins, read_projected, sha, static_fields)
from audit import MACFAX, archive_checks, comparison, coverage, qualify_membership, source_trace
from checks import finalist_table, verify_replay
from ratings import FACTOR_TOL, RATING_TOL, build_season
from roster import donor_2020, load_fetch, replay, scope_from_ratings


def csv(path, frame):
    if path.suffix == ".gz":
        with path.open("xb") as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as target:
                target.write(frame.to_csv(index=False, lineterminator="\n").encode())
    else:
        with path.open("x", encoding="utf8") as target:
            frame.to_csv(target, index=False, lineterminator="\n")


def write(path, data):
    with path.open("x", encoding="utf8") as target:
        json.dump(data, target, indent=2, sort_keys=True, allow_nan=False)
        target.write("\n")


def feature_dictionary(contract):
    definitions = {
        "adj_em": ("ratings", "Cutoff AdjO minus AdjD, points per 100 possessions.", "Eligible paired D1 boxes."),
        "adj_drb_pct": ("adjusted_factors", "Defensive rebound share adjusted against opponent offensive rebound rate.", "Eligible paired D1 boxes."),
        "adj_orb_pct": ("adjusted_factors", "Opponent- and site-adjusted offensive rebounds as percentage of rebound opportunities.", "Eligible paired D1 boxes."),
        "adj_opp_tov_pct": ("adjusted_factors", "Opponent turnover percentage adjusted for opponent offensive TO and site.", "Eligible paired D1 boxes."),
        "ap_poll_week6": ("ap", "Archived Week 6 AP rank. Code 26 only after verified complete poll and confirmed unranked.", "Tenure of publication follows archived early-season poll labeling."),
        "ap_ranked": ("ap", "One for ranked in verified complete Week 6 AP, zero for verified unranked.", "Independent AP poll archive."),
        "pre_unranked_top2": ("ap_and_seed", "One for verified preseason AP unranked team announced as a No. 1 or No. 2 seed.", "Independent preseason rankings and assigned seed."),
        "ft_pct": ("shooting", "Made divided by attempted free throws across validated team-side D1 boxes.", "At least 90% eligible D1 sides with validated shooting and positive attempts."),
        "games_played": ("schedule", "Number of competitive eligible finals against all opponents.", "Final with positive distinct scores and no identified administrative record."),
        "raw_under10": ("residuals", "Share of eligible residuals below minus 10, using margin per 100 possessions plus opponent AdjEM minus own.", "At least 10 verified residuals and 90% coverage."),
        "game_recent10_change": ("residuals", "Mean residual in last ten eligible games, retaining the full boundary date, minus season residual mean.", "At least 10 residuals, 90% season and recent-span coverage."),
        "inside_trapezoid": ("geometry", "Phase 5A trapezoid using corrected AdjEM and tempo in the active non-reclassifying D1 population.", "Null outside known non-reclassifying cohort."),
        "tournament_seed": ("announced_topology", "Original bracket seed number, independent of play-in outcome.", "Announced or retrospective topology with independent field identity and seed parity."),
        "log_seed": ("announced_topology", "Natural logarithm of announced seed.", "Positive seed required."),
        "sos_rank": ("schedule_and_ratings", "Ascending average win probability for baseline AdjEM 0 versus corrected opponents and site. Rank 1 is hardest.", "Competitive eligible D1 schedules with rated opponents and known site."),
        "wab_z": ("schedule_and_ratings", "Actual wins less rank-45 bubble expected wins, z-scored across the eligible rated D1 population with ddof=0.", "Corrected rating of both sides, eligible-game HCA and sigma."),
        "pq_rotation": ("pq200", "Minutes-weighted PQ200 of players meeting the Phase 5 20% rotation threshold.", "Same 90% general game and minute thresholds and validated player identities."),
        "pq_cast": ("pq200", "Minutes-weighted PQ200 of qualified rotation players after removing the highest PQ200 player.", "Same gates plus usable cast."),
        "pq_dispersion": ("pq200", "Minutes-weighted population standard deviation of qualified rotation PQ200.", "Same general coverage gates."),
        "pq_depth": ("pq200", "Squared sum of positive above-baseline production divided by sum of squared above-baseline production.", "Same general coverage gates and positive denominator."),
        "pq_retained": ("pq200_prior", "Share of previous same-program above-baseline value from validated returning player identities.", "Current team, previous national and previous program dual 90% gates. Positive denominator."),
    }
    assert set(definitions) == set(contract["predictor_columns"])
    return pd.DataFrame(dict(predictor=k, family=definitions[k][0], definition=definitions[k][1],
                             scope_or_missingness=definitions[k][2]) for k in contract["predictor_columns"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT)
    args = parser.parse_args()
    destination = args.output.resolve()
    assert destination == DEFAULT or DEFAULT in destination.parents
    if destination.exists():
        raise FileExistsError(f"Use a new destination under {DEFAULT}")
    os.umask(0o077)
    started = time.monotonic()
    before = {"regression": git_snapshot(ROOT), "macfax": git_snapshot(MACFAX)}
    contract, frozen, sources_before = pins()
    trace = source_trace()
    field, old = static_fields(contract)
    days, members, games, boxes, ex21, a21, membership = capture(ARCHIVE["nov21"])
    ex19, a19 = capture(ARCHIVE["nov19"], detailed=False)
    members, games, membership = qualify_membership(members, games, membership)
    admin, corroborated = exclusions()
    print("Verified source hashes and loaded both local archive vintages.", flush=True)
    snapshots, entrants, evidence, sides, diagnostics = {}, {}, [], {}, {}
    for year in YEARS:
        g = games[games.season.eq(year)]
        s, e, a, side, diag = build_season(g, boxes, members[year], days[year], admin, corroborated,
                                           field[field.season.eq(year)])
        snapshots[year], entrants[year], sides[year], diagnostics[year] = s, e, side, diag
        evidence.append(a[["season", "game_id", "game_date", "selection_date", "status", "d1_pair", "reason",
                           "normalizer_input", "earlier_review_supported_inclusion"]])
        print(f"{year}: {len(e)} entrants, {diag['normalization_games']} normalized games", flush=True)
    national = pd.concat(snapshots.values(), ignore_index=True)
    priors = pd.DataFrame(diagnostics.values()).sort_values("season")
    assert priors.efficiency_last_change.lt(RATING_TOL).all() and priors.four_factor_last_change.lt(FACTOR_TOL).all()
    assert priors.last_normalizer_game_date.lt(priors.selection_date).all()
    ledger = pd.concat(evidence, ignore_index=True).sort_values(["season", "game_id"])
    use = ledger[ledger.normalizer_input]
    assert use.reason.eq("eligible").all() and use.game_date.lt(use.selection_date).all() and use.d1_pair.all()
    scope = pd.concat([scope_from_ratings(part) for part in sides.values()] + [donor_2020()], ignore_index=True)
    fetch = load_fetch()
    pq, pq_national, pq_identity = replay(scope, fetch)
    all_inputs = pd.concat(entrants.values(), ignore_index=True)
    predictors = finalist_table(all_inputs, pq, contract)
    assert len(predictors) == 1410
    assert predictors.groupby("season").size().to_dict() == {y: 65 if y <= 2010 else 68 for y in YEARS}
    oldnew = comparison(old, predictors, "pinned_legacy_vs_corrected_entrants")
    rating_cols = KEY + ["adj_o", "adj_d", "adj_em", "adj_tempo", "adj_orb_pct", "adj_drb_pct", "adj_opp_tov_pct"]
    v3_national = read_projected(V3, rating_cols, DT)
    comparison_national = comparison(v3_national, national[rating_cols], "v3_vs_corrected_d1")
    proto = read_projected(EXP / "ratings/strict_rating_prototype.csv", rating_cols, DT)
    compare_prototype = comparison(proto, national[national.season.isin(DEV)][rating_cols],
                                  "phase5_strict_prototype_vs_corrected_d1")
    archive_match, old_priors, exposure = archive_checks({"nov19": a19, "nov21": a21},
                                                        pd.concat([ex19, ex21], ignore_index=True), priors, predictors, ledger)
    invariance = verify_replay(days, games, boxes, members, admin, corroborated, field, snapshots, entrants, sides,
                               diagnostics, fetch, contract)
    print("Passed synthetic future-game, box, member and identity mutations.", flush=True)
    latest_contract, frozen_end, source_end = pins()
    assert contract == latest_contract and frozen == frozen_end and sources_before == source_end
    after = {"regression": git_snapshot(ROOT), "macfax": git_snapshot(MACFAX)}
    for repo in before:
        assert before[repo]["head"] == after[repo]["head"]
        assert before[repo]["tracked_diff_sha256"] == after[repo]["tracked_diff_sha256"]
    assert before["macfax"]["status"] == after["macfax"]["status"]
    ignore = subprocess_check_ignore(destination / "historical_predictor_candidates.csv")
    assert ignore, "Private output path must be Git-ignored"

    destination.mkdir(parents=True, mode=0o700)
    output = {
        "development_predictors.csv": predictors[predictors.season.isin(DEV)],
        "historical_predictor_candidates.csv": predictors[predictors.season.isin(HIST)],
        "national_rating_snapshots.csv.gz": national,
        "national_normalizers.csv": priors,
        "game_eligibility.csv.gz": ledger,
        "cutoff_exclusions_by_season.csv": ledger.groupby(["season", "d1_pair", "reason"], as_index=False).agg(
            games=("game_id", "size"), used_for_normalizers=("normalizer_input", "sum"),
            previously_supported=("earlier_review_supported_inclusion", "sum")),
        "d1_membership_provenance.csv.gz": membership,
        "development_and_historical_exposure.csv": exposure,
        "v3_archive_parity.csv": archive_match,
        "archived_normalizer_exposure.csv": old_priors,
        "predictor_differences.csv": oldnew,
        "national_rating_differences.csv": pd.concat([comparison_national, compare_prototype], ignore_index=True),
        "entrant_feature_coverage.csv": coverage(predictors),
        "entrant_pq_coverage.csv": field[KEY].merge(pq, on=KEY, validate="one_to_one", how="left"),
        "national_pq_coverage.csv": pq_national,
        "pq_box_reconciliation.csv": pq_identity,
        "cutoff_invariance.csv": invariance,
        "feature_dictionary.csv": feature_dictionary(contract),
    }
    for name, frame in output.items():
        csv(destination / name, frame)
    write(destination / "source_lineage.json", trace)
    write(destination / "validation_summary.json", dict(
        historical_source_certified=False, evaluation_ready=False, evaluation_type="reconstructed_retrospective",
        research_review_ready=True, identical_schemas=True, development_entrants=1070, historical_entrants=340,
        static_predictors=len(contract["predictor_columns"]), seasons=len(YEARS), no_evaluation_outcomes_accessed=True,
        normalizer_game_date_checks=int(use.shape[0]), efficiency_and_four_factor_convergence_seasons=len(priors),
        end_to_end_invariance_checks=len(invariance), time_cutoff_policy="Prior stored date only, eligible competitive final",
        original_intakes_held=True, macfax_diff_preserved=True, frozen_hashes_verified=True,
        source_immutability_verified=True, no_database_connection=True, private_output_git_ignored=True))
    write(destination / "verification_manifest.json", dict(
        frozen=frozen, input_sha256=sources_before, git_before=before, git_after=after,
        scripts_sha256={p.name: sha(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
        artifact_sha256={p.name: sha(p) for p in sorted(destination.iterdir())},
        elapsed_seconds=round(time.monotonic()-started, 3),
        maximum_resident_memory_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 2),
        output_bytes=sum(p.stat().st_size for p in destination.iterdir()),
        rounds_outcome_access="None. Source games restricted to dates preceding Selection Sunday plus metadata on that date.",
        bracket_inputs={str(p.relative_to(ROOT)): src for p, src in [
            (EXP / "kaggle/2026/bracket_slots.csv", "16 development DAGs: ten corroborated, six retrospective"),
            (CB / "data/raw/phase14_retrospective_inputs_v1/bracket_slots.csv", "five historical announced DAGs")]},
        cutoff_policy="A final must be stored strictly before the selection date and have two positive unequal scores. "
                      "Known noncompetitive games are excluded. Even earlier reviews that resolve some same-date games do not override this policy.",
        methodology_limitations=["Modern local archive with retrospective correction and no as-of timestamps for all game boxes and identities",
                                 "Game date rule does not timestamp first availability of individual prior-date finals",
                                 "Phase 5 replay pace blend and neutral initialization instead of original full production solver with elevations",
                                 "Complete paired shooting and duration scope, no BPR or elevation prior, conservatively exclude unresolved derived D1 membership",
                                 "Fixed Phase 5 PQ200 and continuity rules, pre-cutoff prior season except the regular-season-only 2020 donor"],
        release_usage="Candidate files for review only. Frozen Phase 14A models and intake holds remain unchanged.",
    ))
    print(f"Completed {len(predictors)} predictor rows in {destination}", flush=True)


def subprocess_check_ignore(path):
    import subprocess
    return subprocess.run(["git", "--no-optional-locks", "check-ignore", "-q", str(path)],
                          cwd=ROOT, check=False).returncode == 0


if __name__ == "__main__":
    main()
