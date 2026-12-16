"""Scoped reads of local archives and already validated Phase 14B sources."""
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CB = HERE.parents[1]
ROOT = CB.parent
RAW = CB / "data/raw"
DEFAULT = RAW / "phase14_remediation_v1"
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.path.extend(str(CB / "scripts" / p) for p in ("phase14_historical_v1", "phase14_retrospective_v1"))

import pandas as pd

from common14 import ANCHOR, AUDIT, DEV, EXP, HIST, KEY, OLD, V3, YEARS, anchored, flag, js, read_projected, sha
from backups import ARCHIVE, rows, unpack

RETRO = RAW / "phase14_retrospective_inputs_v1/audit"
DEV_ORIGINAL = RAW / "phase5_integration_v1/development_predictors.csv"
HIST_ORIGINAL = AUDIT / "unreleased_predictor_candidates.csv"
DT = {k: str for k in ("game_id", "team_id", "opp_id", "opponent_id")}
ADMIN = ("confirmed_administrative",)
NAT = ("avg_ortg", "avg_pace", "avg_efg", "avg_tov", "avg_orb", "avg_ftr")
STATS = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "tov")
RECORD = ("id", "season_year", "game_date", "status")
MATCH = ("home_team_id", "away_team_id", "home_score", "away_score", "neutral_site",
         "period_count", "went_to_ot", "source")
RATING_AUDIT = ("adj_o", "adj_d", "adj_em", "adj_tempo", "adj_orb_pct", "adj_drb_pct", "adj_opp_tov_pct",
                "wab", "sos_rank", "games_played")
AP_SEED = ("ap_poll_week6", "ap_ranked", "pre_unranked_top2", "tournament_seed")


def selected(fields, condition):
    return lambda buf, positions: condition(unpack(buf, positions, fields))


def capture(archive, detailed=True):
    by_id = {}
    for row in rows(archive, "core_season", ("id", "year", "selection_sunday_date"),
                    selected(("year",), lambda r: r["year"] in set(map(str, YEARS)))):
        by_id[row["id"]] = (int(row["year"]), row["selection_sunday_date"])
    assert set(y for y, _ in by_id.values()) == set(YEARS)
    assert all(day for _, day in by_id.values())
    days = dict(by_id.values())
    string_days = {str(y): d for y, d in days.items()}

    members = {y: {} for y in YEARS}
    membership_sources = []
    cols = ("season_id", "team_id", "is_d1", "is_reclassifying", "source")
    for r in rows(archive, "core_teamseasonmembership", cols,
                  selected(("season_id", "is_d1"), lambda r: r["season_id"] in by_id and r["is_d1"] == "t")):
        y = by_id[r["season_id"]][0]
        reclass = {"t": True, "f": False, None: None}[r["is_reclassifying"]]
        members[y][r["team_id"]] = reclass
        membership_sources.append(dict(season=y, team_id=r["team_id"], membership_source=r["source"],
                                       is_reclassifying=reclass))

    def in_date(r):
        return (r["season_year"] in string_days and r["game_date"] is not None
                and r["game_date"] <= string_days[r["season_year"]])

    games = {}
    bounds = {}
    team_fields = ("home_team_id", "away_team_id")
    for r in rows(archive, "core_game", RECORD + team_fields,
                  selected(("season_year", "game_date"), in_date)):
        year = int(r["season_year"])
        d1 = members[year]
        h, a = r["home_team_id"] in d1, r["away_team_id"] in d1
        if h and a and r["status"] == "final":
            bounds[r["id"]] = year
        if detailed and (h or a):
            games[r["id"]] = dict(r, d1_home=h, d1_away=a)
    # Keep no same-day scores or box details in the reconstruction input. Status and ID above suffice for counts.
    if detailed:
        dated = {k for k, r in games.items()
                 if r["status"] == "final" and r["game_date"] < string_days[r["season_year"]]}
        for r in rows(archive, "core_game", ("id",) + MATCH, selected(("id",), lambda r: r["id"] in dated)):
            games[r["id"]].update(r)

    pre_boxes = defaultdict(set)
    box_rows = []
    box_fields = ("game_id", "team_id", "opponent_id") + STATS + ("minutes", "home_away")

    def box_seen(r):
        game = r["game_id"]
        if game in bounds:
            year = bounds[game]
            if r["team_id"] in members[year] and r["opponent_id"] in members[year]:
                pre_boxes[year].add(game)
            return detailed and game in dated
        return False

    for r in rows(archive, "core_teamgamestats", box_fields,
                  selected(("game_id", "team_id", "opponent_id"), box_seen)):
        box_rows.append(r)
    bound_count = {}
    for year in bounds.values():
        bound_count[year] = bound_count.get(year, 0) + 1
    exposure = []
    for r in rows(archive, "core_nationalaverages", ("season_id", "total_games") + NAT,
                  selected(("season_id",), lambda r: r["season_id"] in by_id)):
        y = by_id[r["season_id"]][0]
        exposure.append(dict(season=y, archive=archive.name, archived_normalizer_distinct_games=int(r["total_games"]),
                           eligible_upper_bound_final_d1=bound_count[y], eligible_upper_bound_with_box=len(pre_boxes[y]),
                           minimum_later_games_in_scope=int(r["total_games"]) - len(pre_boxes[y]),
                           **{field: float(r[field]) for field in NAT}))
    old = []
    for r in rows(archive, "core_teamseasonratings", ("team_id", "season_id", "computed_at") + RATING_AUDIT,
                  selected(("season_id", "is_pre_tournament"),
                           lambda r: r["season_id"] in by_id and r["is_pre_tournament"] == "t")):
        old.append(dict(season=by_id[r["season_id"]][0], **r))
    archived = pd.DataFrame(old).drop(columns="season_id").astype({field: float for field in RATING_AUDIT})
    assert not archived.duplicated(KEY).any()
    if not detailed:
        return pd.DataFrame(exposure), archived
    g = pd.DataFrame(games.values()).rename(columns={"id": "game_id", "season_year": "season"})
    g["season"] = g.season.astype(int)
    for col in ("home_score", "away_score", "period_count"):
        g[col] = pd.to_numeric(g[col])
    for col in ("went_to_ot", "neutral_site"):
        # Keep unknown distinct from false in the evidence.
        g[col] = g[col].map({"t": True, "f": False}).astype("boolean")
    b = pd.DataFrame(box_rows)
    for field in STATS + ("minutes",):
        b[field] = pd.to_numeric(b[field])
    assert not b.duplicated(["game_id", "team_id"]).any()
    return days, members, g, b, pd.DataFrame(exposure), archived, pd.DataFrame(membership_sources)


def git_snapshot(repo):
    def git(*args):
        return subprocess.check_output(["git", "--no-optional-locks", *args], cwd=repo)
    import hashlib

    return dict(head=git("rev-parse", "HEAD").decode().strip(),
                status=git("status", "--short", "--branch").decode().splitlines(),
                tracked_diff_sha256=hashlib.sha256(git("diff", "--binary", "HEAD")).hexdigest())


def pins():
    contract, recorded = anchored()
    guards = [ANCHOR / name for name in ("run_manifest.json", "finalist_protocol.json", "fitted_parameters.json",
                                         "historical_input_contract.json")]
    paths = guards + [HERE.parent / "phase14_historical_v1/phase14b_validate_intake.py", V3, DEV_ORIGINAL,
                     HIST_ORIGINAL, AUDIT / "aggregate_validation.json", AUDIT / "capture_manifest.json",
                     AUDIT / "development_definition_replay.csv", AUDIT / "ap_poll_validation.csv",
                     RETRO / "aggregate_audit.md", RETRO / "validation_summary.json", RETRO / "target_game_evidence.csv",
                     EXP / "cutoff/eligibility.csv", EXP / "cutoff/same_day_evidence.csv",
                     RETRO.parent / "bracket_teams.csv", RETRO.parent / "bracket_slots.csv",
                     EXP / "kaggle/2026/bracket_teams.csv", EXP / "kaggle/2026/bracket_slots.csv",
                     EXP / "kaggle/2026/team_crosswalk.csv", OLD / "kaggle/2026/MTeamConferences.csv",
                     EXP / "ratings/strict_rating_prototype.csv",
                     EXP / "brackets/announced_teams.csv", EXP / "brackets/announced_nodes.csv",
                     AUDIT / "captures/players.csv.gz", AUDIT / "captures/games.csv.gz",
                     ROOT / "data/raw/roster_team_games.csv", RAW / "phase5_team_games.csv",
                     HERE.parent / "phase5_expansion_v1/rating_prototype.py",
                     HERE.parent / "phase5_expansion_v1/player_quality.py",
                     HERE.parent / "phase14_historical_v1/players.py",
                     HERE.parent / "phase14_historical_v1/scores.py",
                     HERE.parent / "05a_existing_features.py", HERE.parent / "phase5_integration_v1/snapshots.py",
                     ARCHIVE["nov19"], ARCHIVE["nov21"]]
    for year in DEV + (2020,):
        paths.extend([OLD / f"macfax/player_boxes/{year}.csv.gz", EXP / f"team_boxes/{year}.csv.gz"])
    checks = {os.path.relpath(path, ROOT): sha(path) for path in paths}
    for gate in (RAW / "phase14_historical_inputs_v1/predictors.csv",
                 RAW / "phase14_retrospective_inputs_v1/predictors.csv"):
        assert not gate.exists(), "Original hold unexpectedly opened"
    return contract, recorded, checks


def static_fields(contract):
    cols = KEY + list(contract["predictor_columns"])
    dev = read_projected(DEV_ORIGINAL, cols, DT)
    hist = read_projected(HIST_ORIGINAL, cols, DT)
    assert len(dev) == 1070 and len(hist) == 340
    original = pd.concat([dev, hist], ignore_index=True)
    assert set(original.season) == set(YEARS) and not original.duplicated(KEY).any()
    fields = original[KEY + list(AP_SEED)].copy()
    assert not fields[["ap_ranked", "pre_unranked_top2", "tournament_seed"]].isna().any().any()
    assert fields.ap_ranked.isin((0, 1)).all()
    assert fields.ap_ranked.eq(fields.ap_poll_week6.between(1, 25)).all()
    assert fields.loc[fields.ap_ranked.eq(0), "ap_poll_week6"].eq(26).all()
    polls = read_projected(AUDIT / "ap_poll_validation.csv",
                           ["season", "edition", "complete", "matched_ranked", "publication_date"])
    assert set(polls.season) == set(YEARS) and not polls.duplicated(["season", "edition"]).any()
    assert len(polls) == 2 * len(YEARS) and flag(polls.complete).all()
    dated = polls[polls.publication_date.notna()]
    assert dated.publication_date.lt(dated.season.astype(str) + '-01-01').all()
    for years, path in ((DEV, EXP / "kaggle/2026/bracket_teams.csv"),
                        (HIST, RETRO.parent / "bracket_teams.csv")):
        announced = read_projected(path, KEY + ["seed"], DT)
        part = fields[fields.season.isin(years)].merge(announced, on=KEY, how="outer", validate="one_to_one")
        assert part.seed.eq(part.tournament_seed).all()
    return fields, original


def exclusions():
    hist = read_projected(RETRO / "target_game_evidence.csv",
                          ["season", "game_id", "classification", "admit_in_conservative_date_sensitivity"], DT)
    dev = read_projected(EXP / "cutoff/same_day_evidence.csv",
                         ["season", "game_id", "reason", "strict_include"], DT)
    wider = read_projected(EXP / "cutoff/eligibility.csv",
                           ["season", "game_id", "reason", "strict_include"], DT)
    admin = hist[hist.classification.isin(ADMIN)][["season", "game_id"]]
    other = wider[wider.reason.str.contains("admin|unplayed|forfeit|noncompetitive|cancel|no_contest", case=False, na=False)]
    admin = pd.concat([admin, other[["season", "game_id"]]]).drop_duplicates()
    corroborated = pd.concat([hist[flag(hist.admit_in_conservative_date_sensitivity)][["season", "game_id"]],
                              dev[flag(dev.strict_include)][["season", "game_id"]]]).drop_duplicates()
    return set(admin.itertuples(index=False, name=None)), set(corroborated.itertuples(index=False, name=None))
