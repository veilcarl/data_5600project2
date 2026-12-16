"""Write the aggregate cutoff remediation report and consolidated SHA-256 manifest."""
import argparse
import json
import os
from pathlib import Path
import platform

import numpy as np
import pandas as pd
import scipy

from audit import MACFAX
from sources import DEFAULT, ROOT, git_snapshot, js, pins, sha


def load(release, filename):
    return pd.read_csv(release / filename)


def render(release, manifest, independent, final_status):
    normal = load(release, "national_normalizers.csv")
    game_exposure = load(release, "archived_normalizer_exposure.csv")
    possession_exposure = load(release, "archived_possession_exposure.csv")
    compare = load(release, "predictor_differences.csv")
    coverage = load(release, "entrant_feature_coverage.csv")
    ledger = load(release, "cutoff_exclusions_by_season.csv")
    nat_compare = load(release, "national_rating_differences.csv")
    membership = load(release, "d1_membership_provenance.csv.gz")
    records = load(release, "pq_box_reconciliation.csv")
    game_min = game_exposure.groupby("season").minimum_later_games_in_scope.min()
    pos_min = possession_exposure.groupby("season").minimum_later_possession_side_sum.min()
    pos_shares = possession_exposure.minimum_later_share
    rates = compare[compare.feature.eq("adj_em")].set_index("season")
    trap = compare[compare.feature.eq("inside_trapezoid")].set_index("season")
    comparison = compare.groupby("feature").agg(changed=("changed", "sum"), maximum=("max_abs", "max"),
                                                lost=("lost", "sum"), gained=("gained", "sum"))
    reasons = ledger[ledger.d1_pair].groupby("reason").games.sum()
    previous_known = ledger[ledger.d1_pair].previously_supported.sum()
    coverage["period"] = np.where(coverage.season < 2022, "development", "historical")
    missing = coverage.pivot_table(index="feature", columns="period", values="missing", aggfunc="sum")
    headline = f"""# Phase 14R cutoff-safe predictor reconstruction

**Ready for independent research review. The frozen Phase 14A evaluation and original intake releases remain on hold.** The new local release contains 1,070 development entrants and 340 historical entrants with identical schemas and 21 frozen static predictor fields. It also contains the deterministic regional elite count in a separate table. Its only rating inputs are reconstructed from a consistent prior-stored-date cutoff. Source archives are retrospective, and the reconstruction changes the feature values used to fit the original frozen parameters. The release records `historical_source_certified=false`, `evaluation_ready=false` and `evaluation_type=reconstructed_retrospective`. The original models, contracts and evaluation protocol retain their hashes.

## Confirmed exposure and additional dependencies

MacFax revision `7bcbfd5` runs the full-season national averages, ratings, HCA and sigma before the pre-tournament chain. The pre-tournament efficiency and four-factor commands read the shared national row. SOS uses the resulting pre-labeled opponent ratings. Trapezoid and the two residual features inherit the same dependency. The vintage WAB helper also resolves opponents through `TeamSeasonRatings.objects`, whose default manager selects post-tournament ratings. That is a separate confirmed path even with a filtered game list.

The November 19 and November 21 backups match the `e0fc218` v3 export across all 21 seasons for all ten projected rating, schedule and record fields in the archive comparison. The two archives each show at least **{game_min.sum():,} later games** in the normalizer query scope and **{pos_min.sum():,.2f} later possession-side credits** in the actual aggregation. A game can contribute two credits because the original routine adds the average of the two possession estimates once for each eligible team side. The per-season comparison admits even same-date finals on the pre side and uses only prior or same-date box metadata and the stored season totals. The possession proof establishes that later games contributed to the arithmetic in every season and does not read later scores, opponents or box values. The lower-bound fraction of stored possessions varies from {pos_shares.min():.2%} to {pos_shares.max():.2%}. The two archive counts are separate checks of the same vintage.

Raw free throws and games played have no direct dependency on national normalizers. Their original date-inclusive scopes could count unavailable or administrative rows. PQ200 and prior retention have separate game and identity exposure. Source evidence did not establish post-cutoff player-performance leakage into the existing PQ fields. The replays show the effect of the changed eligible input scope and do not establish when a provider first published an individual box or identity record. Independently audited AP polls, seeds and region assignments have no rating path. The previously established 2026 neutral-site revision `1aa489c` and the SOS cancellation revision `6f56386` are methodology changes distinct from the legacy contamination.

[Source code lineage](source_lineage.json) · [V3 archive matches](v3_archive_parity.csv) · [Exposure by predictor family](development_and_historical_exposure.csv) · [Distinct game bounds](archived_normalizer_exposure.csv) · [Possession bounds](archived_possession_exposure.csv)

## Season differences

AdjEM statistics compare the pinned legacy entrant predictors with the corrected entrant predictors. They combine the cutoff, input-quality and methodology changes documented below. Trapezoid columns count entrants moving inside or outside. The upper-bound calculation is separate from the corrected input mask.
"""
    season_table = [
        "| Season | Later games at least | Later possession-side credits at least | Corrected normalizer games | AdjEM mean absolute | Median absolute | Maximum absolute | Spearman | Into / out of Trapezoid |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    norm = normal.set_index("season")
    for y, r in rates.iterrows():
        d = trap.loc[y]
        season_table.append(
            f"| {y} | {game_min[y]:,} | {pos_min[y]:,.0f} | {norm.loc[y, 'normalization_games']:,} | "
            f"{r.mean_abs:.4f} | {r.median_abs:.4f} | {r.max_abs:.4f} | {r.spearman:.5f} | "
            f"{int(d.flags_added)} / {int(d.flags_removed)} |")
    parity = nat_compare[nat_compare.comparison.eq("phase5_strict_prototype_vs_corrected_d1")]
    em = parity[parity.feature.eq("adj_em")]
    pace = parity[parity.feature.eq("adj_tempo")]
    em_mean = (em.mean_abs * em.comparable).sum() / em.comparable.sum()
    pace_mean = (pace.mean_abs * pace.comparable).sum() / pace.comparable.sum()
    methods = f"""
The population-weighted mean absolute difference from the Phase 5 strict prototype across comparable development national rows is {em_mean:.4f} AdjEM and {pace_mean:.4f} possessions of tempo. The maximum differences are {em.max_abs.max():.4f} and {pace.max_abs.max():.4f}, respectively. The Phase 5 comparison changes the underlying date mask and archived box scope as well as convergence and other controls. It gives the scale of departure from the prototype. The observed legacy-versus-corrected differences do not identify the isolated effect of the contaminated normalization.

[Entrant differences, all 21 static fields](predictor_differences.csv) · [National ratings and prototype comparison](national_rating_differences.csv)

## Corrected cutoff and rating lineage

- A game needs an archived final status, a stored date strictly before Selection Sunday, two positive unequal scores and no established administrative or unplayed adjudication. The archive provides no uniform wall-clock final timestamp. The date rule is applied identically in development and historical seasons. It excludes {reasons["same_stored_date_conservative_exclusion"]:,} same-stored-date D1 finals, including {previous_known:,} that earlier reviews supported including under less restrictive date or evidence rules. The ledger also identifies {reasons["verified_administrative"]:,} verified administrative D1 records, {reasons["nonfinal_or_unplayed"]:,} nonfinal rows and {reasons["zero_placeholder_or_unverified"]:,} D1 records with a zero placeholder or unverified competitive score. The last group has no blanket administrative certification. It receives no valid game credit.
- The national rating calculations use {normal.normalization_games.sum():,} D1 games with two reconciled box sides, verified shooting arithmetic, positive possessions, known site and usable duration. Average possessions per game are the mean of `FGA − OREB + TOV + 0.44 × FTA` on the two sides. The box convention follows MacFax for ORtg, per-40 tempo, eFG, TO, ORB and free-throw rate. The iterative efficiency replay initializes with cutoff national averages, applies site and possession-weighted recency, and freezes the schedule-importance weights at the Phase 5 adaptive iteration. Dynamic shrinkage anchors to cutoff averages. The pace adjustment blends the opponent pace and cutoff national pace as in the Phase 5 prototype. Four-factor adjustment uses the Phase 5 opponent-ratio formulas, with a factor-specific denominator where raw observations are undefined.
- Older MacFax production initialized from team raw metrics and used an unblended opponent pace ratio and venue elevation. Historical exact runtime configuration and timestamped elevation inputs remain unverified. This reconstruction uses the two supported neutral-site indicators and excludes elevation and BPR priors. The method remains a research replay with documented differences from production. ORtg, DRtg and tempo each meet a maximum component change below 0.001 in {normal.efficiency_iterations.min()}–{normal.efficiency_iterations.max()} iterations. Four-factor changes fall below 0.01 in {normal.four_factor_iterations.min()}–{normal.four_factor_iterations.max()} iterations.
- Season-level D1 designation comes from season-specific ESPN metadata and recorded membership rulings. Of {int(membership.membership_source.eq("derived_games").sum())} schedule-derived designations in early seasons, {int(membership.basis.eq("independent_same_season_conference_membership").sum())} have independent same-season conference corroboration in the authorized local table. One unmatched designation, South Dakota State in 2005, is held outside the rating population. Its otherwise eligible games can count toward an existing D1 opponent's all-opponent record. A team must also have a valid eligible paired box for national rating and ranking membership. The Trapezoid population excludes reclassifying teams using historical season tags. Contemporary versions of every membership ruling and transition tag are unavailable.
- SOS applies the MacFax baseline logistic scale to eligible D1 opponents rated at the same cutoff. SOS and WAB admit eligible score-only finals when both teams have cutoff ratings and site evidence. The vintage schedule queries started from team-box rows. WAB uses a cutoff national rank-45 bubble team, harmonic tempo, multiplicative efficiencies and a CDF. Home-court advantage is the mean eligible home residual against corrected neutral strength, and sigma is the eligible final-margin residual standard deviation. Across seasons, reconstructed HCA is {normal.cutoff_hca.min():.2f}–{normal.cutoff_hca.max():.2f} and sigma is {normal.cutoff_sigma.min():.2f}–{normal.cutoff_sigma.max():.2f} points. WAB is standardized over active eligible national D1 teams. These are in-sample schedule normalizers. Trapezoid boundaries and residual features use the corrected national snapshot and its eligible game mask.
- The same frozen formula computes PQ200 from validated player boxes. Its per-40 numerator is points plus rebounds, assists, steals and blocks, minus missed field goals, missed free throws and turnovers. The 200-minute prior shrinks to the eligible national mean weighted by minutes. Rotation requires 20% of available individual minutes. The original dual 90% game and minute requirements still apply. Prior retention uses only previous-season and current-season eligible appearances linked by both MacFax and provider IDs under the original coverage rules. The pin for the cancelled 2020 season is a D1 regular-season-only donor through March 12. It creates no entrant or rating snapshot for 2020. The player-source reconciliation found {records.mismatched_date_participants_or_score.sum():,} mismatches among matched cutoff keys. Missing source boxes remain missing. The date when every historical player identifier became available is unresolved, and retrospective identity merges may remain in the provider data.
- The two original bracket sources stay pinned, including ten corroborated and six retrospective development editions and five independently verified historical announced editions. The separate `d_em_region_elite` sidecar counts other teams in the announced region at or above the field's tenth-highest corrected AdjEM. It uses announced region assignments and contains no realized advancement. Regeneration of learned `x_em_burden` belongs to statistical revalidation. Earlier rankings supply AP fields unchanged and 26 means verified unranked. Some early Week 6 editions lack a day-level publication date in the Phase 14B inventory, though their early-season edition and complete rank lists were independently verified.

[Cutoff ledger](game_eligibility.csv.gz) · [Cutoff counts and reasons](cutoff_exclusions_by_season.csv) · [Membership provenance](d1_membership_provenance.csv.gz) · [Normalizers and convergence](national_normalizers.csv) · [Ratings](national_rating_snapshots.csv.gz) · [PQ reconciliation](pq_box_reconciliation.csv) · [National PQ coverage](national_pq_coverage.csv) · [Feature definitions](feature_dictionary.csv)

## Coverage and predictor impact

All fields retain the complete announced field and canonical entrant keys. The eight partially populated fields below carry nulls. The remaining 13 static fields are complete. The Phase 5 strict shooting gate requires 90% verified D1 sides with positive aggregate attempts. It was absent from the original stored FT column, accounting for the change in missingness. Residuals retain the 10-game and 90% gates. Early box coverage limits remain most pronounced in 2005, 2012 and 2013. Prior retention also requires usable prior national and program histories, including a missing prior donor for 2005.

| Predictor | Development missing / 1,070 | Historical missing / 340 |
| --- | ---: | ---: |"""
    partial = []
    for name, m in missing.iterrows():
        if m.development + m.historical:
            partial.append(f"| `{name}` | {int(m.development)} | {int(m.historical)} |")
    coverage_section = f"""
On comparable values, SOS rank changed for {int(comparison.loc["sos_rank", "changed"]):,} entrants, up to {comparison.loc["sos_rank", "maximum"]:.0f} ranks. WAB z changed for all {int(comparison.loc["wab_z", "changed"]):,} entrants, by up to {comparison.loc["wab_z", "maximum"]:.3f} standard deviations. Adjusted DRB, ORB and opponent turnover changes reached {comparison.loc["adj_drb_pct", "maximum"]:.3f}, {comparison.loc["adj_orb_pct", "maximum"]:.3f} and {comparison.loc["adj_opp_tov_pct", "maximum"]:.3f} percentage points. Trapezoid flags changed for {int(trap.changed.sum())} entrants. The largest differences were {100 * comparison.loc["raw_under10", "maximum"]:.2f} percentage points for underperformance share, {comparison.loc["game_recent10_change", "maximum"]:.2f} points per 100 possessions for recent adjusted form, {comparison.loc["pq_rotation", "maximum"]:.3f} PQ units for rotation, and {100 * comparison.loc["pq_retained", "maximum"]:.2f} percentage points for retained prior value. AP and seed fields retained exact numeric parity. No PQ field gained or lost a null versus the pinned legacy inputs.

[Coverage by season and predictor](entrant_feature_coverage.csv) · [PQ entrant gates and missingness reasons](entrant_pq_coverage.csv) · [Predictor difference details](predictor_differences.csv)

## Verification and reproduction

All {normal.normalization_games.sum():,} corrected normalizer games pass the prior-date rule. The replay's six future-game, future-membership and future-player mutation checks match the complete static pipeline bit for bit. The independent verifier tests an internally consistent game with team boxes and player scoring, both with and without eligible dates. Post-cutoff, same-date, administrative and unplayed variants leave the national ratings, the frozen-schema table, PQ200, prior retention and regional elite counts unchanged. The eligible earlier-date positive control changes the national ratings and the entrant predictor table, including PQ200 rotation.

The main run took {manifest["elapsed_seconds"]:.1f} seconds and used {manifest["maximum_resident_memory_mib"]:.0f} MiB peak RSS. The independent pipeline check took {independent["seconds"]:.1f} seconds and used {independent["maximum_resident_memory_mib"]:.0f} MiB. The main private output was {manifest["output_bytes"] / 1024**2:.2f} MiB. The only PostgreSQL tooling used was `pg_restore --data-only -t … -f -` on local backup files with projected output and no database connection. There were no live database queries or writes, production calls, external downloads, model operations or access to 2022–2026 tournament evaluation outcomes.

From the regression repository root, use an unused destination under the Phase 14R private directory. The scripts stop if their output files already exist.

```bash
p=crystal_ball/scripts/phase14_remediation_v1
out=crystal_ball/data/raw/phase14_remediation_v1/reproduction
.venv/bin/python -B "$p/run.py" --output "$out"
.venv/bin/python -B "$p/tests/verify.py" --release "$out"
.venv/bin/python -B "$p/tests/normalizers.py" --release "$out"
.venv/bin/python -B "$p/report.py" --release "$out"
```

Two repositories stayed at their initial heads. Regression `{final_status["regression"]["head"]}` has the new isolated untracked scripts and its original untracked work. MacFax `{final_status["macfax"]["head"]}` retains its original four edits and tracked diff SHA-256 `{final_status["macfax"]["tracked_diff_sha256"]}`. MacFax files, database, configurations, services and containers were untouched. There were no commits or pushes.

[Validation summary](validation_summary.json) · [Mutation checks](cutoff_invariance.csv) · [Independent verification](independent_validation.json) · [Input and output SHA-256 manifest](release_verification.json)

## Readiness recommendation

The corrected data support an explicitly retrospective research reconstruction and are ready for independent data review. Keep this release outside the original Phase 14A evaluation protocol. The vintage contamination affects the original development features as well as the historical candidates, so the frozen parameters cannot establish a clean historical evaluation. An independently reviewed revision needs corrected development revalidation and newly generated learned bracket features before historical statistical evaluation. The date rule, retrospective provider corrections, incomplete box seasons and historically uncertified membership and identity metadata remain part of any interpretation.
"""
    return headline + "\n" + "\n".join(season_table) + "\n" + methods + "\n".join(partial) + "\n" + coverage_section


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", type=Path, default=DEFAULT)
    opts = parser.parse_args()
    release = opts.release.resolve()
    assert release == DEFAULT or DEFAULT in release.parents
    manifest = js(release / "verification_manifest.json")
    independent = js(release / "independent_validation.json")
    assert independent["passed"] and independent["main_manifest_sha256"] == sha(release / "verification_manifest.json")
    assert independent["sidecar_sha256"] == sha(release / "deterministic_bracket_predictors.csv")
    for name, digest in manifest["artifact_sha256"].items():
        assert sha(release / name) == digest
    assert pins()[2] == manifest["input_sha256"]
    final = {"regression": git_snapshot(ROOT), "macfax": git_snapshot(MACFAX)}
    for repo, record in final.items():
        assert record["head"] == manifest["git_before"][repo]["head"]
        assert record["tracked_diff_sha256"] == manifest["git_before"][repo]["tracked_diff_sha256"]
    assert final["macfax"]["status"] == manifest["git_before"]["macfax"]["status"]
    report = render(release, manifest, independent, final)
    os.umask(0o077)
    with (release / "technical_report.md").open("x", encoding="utf8") as f:
        f.write(report)
    files = {p.name: sha(p) for p in sorted(release.iterdir()) if p.is_file()}
    assert files and "release_verification.json" not in files
    scripts = {str(p.relative_to(Path(__file__).parent)): sha(p)
               for p in sorted(Path(__file__).parent.rglob("*.py"))}
    with (release / "release_verification.json").open("x", encoding="utf8") as f:
        json.dump(dict(artifacts_sha256=files, inputs_sha256=manifest["input_sha256"], scripts_sha256=scripts,
                       initial_git_status=manifest["git_before"], final_git_status=final,
                       evaluation_type="reconstructed_retrospective", historical_source_certified=False,
                       evaluation_ready=False, research_review_ready=True, model_operations=False,
                       python=platform.python_version(), pandas=pd.__version__, numpy=np.__version__,
                       scipy=scipy.__version__), f, sort_keys=True, indent=2)
        f.write("\n")
    print(sha(release / "release_verification.json"))


if __name__ == "__main__":
    main()
