"""Cutoff-first rating replay and downstream static team predictors."""
import numpy as np
import pandas as pd
from scipy.special import expit, ndtr

from sources import KEY, STATS
from scores import geom, snap
from rating_prototype import FACTOR_NAMES, game_factors, national

SITE_FACTOR = {"neutral": 1., "home": .9862, "away": 1.0140}
DEF_FACTOR = {"neutral": 1., "home": 1.0140, "away": .9862}
SIDES = ["game_id", "team_id"]
RATING_TOL = .001
FACTOR_TOL = .01
MIN_BOX_FRACTION = .90


def scope(games, boxes, cutoff, admin, corroborated):
    g = games.copy()
    assert not g.game_id.duplicated().any()
    game_keys = list(zip(g.season, g.game_id))
    previous = g.game_date.lt(cutoff)
    final = g.status.eq("final")
    administrative = pd.Series([key in admin for key in game_keys], index=g.index)
    zero = g.home_score.eq(0) | g.away_score.eq(0)
    positive = g.home_score.gt(0) & g.away_score.gt(0)
    unique_score = g.home_score.ne(g.away_score)
    distinct_teams = g.home_team_id.ne(g.away_team_id)
    g["reason"] = np.select(
        [g.game_date.isna(), g.game_date.gt(cutoff), administrative, ~final, ~previous, zero,
         ~positive, ~unique_score, ~distinct_teams],
        ["unknown_date", "after_cutoff", "verified_administrative", "nonfinal_or_unplayed",
         "same_stored_date_conservative_exclusion", "zero_placeholder_or_unverified",
         "score_unavailable_or_invalid", "tied_final", "identity_conflict"], default="eligible")
    g["earlier_review_supported_inclusion"] = [key in corroborated for key in game_keys]
    g["d1_pair"] = g.d1_home & g.d1_away
    g["selection_date"] = cutoff
    mask = g.reason.eq("eligible")
    assert g.loc[mask, "game_date"].lt(cutoff).all()
    eligible = g[mask]
    d1 = eligible[eligible.d1_pair]
    side = pd.concat([
        d1.rename(columns={f"{team}_team_id": "team_id", f"{opp}_team_id": "opp_id",
                           f"{team}_score": "final_points", f"{opp}_score": "opp_pts"}).assign(
                               is_home=team == "home")
        for team, opp in (("home", "away"), ("away", "home"))
    ], ignore_index=True)
    side = side.merge(boxes, on=SIDES, how="left", validate="one_to_one")
    side = side.sort_values(SIDES).reset_index(drop=True)
    explicit_neutral = side.neutral_site.fillna(False).to_numpy(bool)
    box_neutral = (side.home_away.eq("N") & side.opponent_id.eq(side.opp_id) &
                   side.final_points.eq(side.pts)).groupby(side.game_id).transform("any")
    side["site"] = np.where(explicit_neutral | box_neutral, "neutral", np.where(side.is_home, "home", "away"))
    side["neutral_box_only"] = box_neutral & ~explicit_neutral
    side["game_minutes"] = (40 + 5 * (side.period_count - 2)).where(
        side.period_count.between(2, 18) &
        side.went_to_ot.fillna(False).eq(side.period_count.gt(2)))
    # For competition with a valid score, explicit regulation flags support 40 minutes.
    fallback = side.period_count.isna() & side.went_to_ot.eq(False).fillna(False)
    side.loc[fallback, "game_minutes"] = 40
    side["duration_fallback"] = fallback
    side["box_identity_ok"] = side.opponent_id.eq(side.opp_id) & side.final_points.eq(side.pts)
    s = side
    shooting = (s.box_identity_ok & s[list(STATS[:7])].ge(0).all(axis=1) & s.fga.gt(0) &
                s.fgm.le(s.fga) & s.fg3m.le(s.fgm) & s.fg3m.le(s.fg3a) & s.fg3a.le(s.fga) &
                (s.fgm - s.fg3m).le(s.fga - s.fg3a) & s.ftm.le(s.fta) &
                (2 * s.fgm + s.fg3m + s.ftm).eq(s.pts))
    s["shooting_valid"] = shooting
    complete = (shooting & s[["oreb", "dreb", "tov"]].ge(0).all(axis=1) &
                s.neutral_site.notna() & s.game_minutes.notna())
    full_pair = complete.groupby(s.game_id).transform("all")
    p = game_factors(s[full_pair].rename(columns={"opp_pts": "opponent_final_points"}))
    if p.empty:
        raise ValueError("No paired verified box scores before cutoff")
    n_per_game = p.groupby("game_id").size()
    assert n_per_game.eq(2).all() and p.game_date.lt(cutoff).all()
    g["normalizer_input"] = g.game_id.isin(n_per_game.index)
    assert not (g.normalizer_input & ~mask).any()
    return g, eligible, side, p


def sums(groups, values, n):
    return np.column_stack([np.bincount(groups, weights=x, minlength=n) for x in values.T])


def iteration(p, nat, ids, cutoff, shrinkage, freeze):
    """Phase 5 replay equations, with audited convergence for all three components."""
    n = len(ids)
    team, opp = p.team_index.to_numpy(), p.opp_index.to_numpy()
    priors = np.array([nat.avg_ortg, nat.avg_ortg, nat.avg_pace])
    adj = np.tile(priors, (n, 1))
    poss = p.poss_team.to_numpy()
    raw = np.column_stack((100 * p.pts / poss * p.site.map(SITE_FACTOR),
                           100 * p.opp_pts / poss * p.site.map(DEF_FACTOR),
                           40 * poss / p.game_minutes))
    elapsed = (pd.Timestamp(cutoff) - pd.to_datetime(p.game_date)).dt.days
    recency = np.exp(-.004 * elapsed.to_numpy())
    # Same possessions-weighted rescale as the shared in-memory replay.
    recency *= (np.bincount(team, weights=poss, minlength=n) /
                np.bincount(team, weights=poss * recency, minlength=n))[team]
    base_weight = poss * recency
    scale = np.ones(n)
    for turn in range(1, 751):
        opponent = adj[opp]
        denom = np.column_stack((opponent[:, 1], opponent[:, 0], (opponent[:, 2] + nat.avg_pace) / 2))
        val = raw * priors / denom
        if turn <= freeze:
            em = adj[:, 0] - adj[:, 1]
            gap = np.abs(em[team] - em[opp])
            fundamental = np.maximum(.35, 1 / (1 + (gap / 40.) ** 2))
            close = np.maximum(0, gap - np.abs(val[:, 0] - val[:, 1]))
            importance = np.minimum(1., fundamental * (1 + .40 * (1 - np.exp(-close / 12))))
        weight = base_weight * importance * scale[team]
        new = ((sums(team, val * weight[:, None], n) + shrinkage * priors) /
               (np.bincount(team, weights=weight, minlength=n) + shrinkage)[:, None])
        delta = float(np.max(np.abs(new - adj)))
        adj = new
        if turn == freeze:
            scale = np.clip(np.bincount(team, weights=base_weight, minlength=n) /
                            np.bincount(team, weights=base_weight * importance, minlength=n), .85, 1.30)
        if turn > freeze and delta < RATING_TOL:
            return adj, turn, delta
    raise ValueError(f"Efficiency/tempo failed to converge: max delta {delta:.5g}")


def factors(p, nat, n, shrinkage):
    """Phase 5 factor ratio adjustments with explicit update residuals."""
    team, opp = p.team_index.to_numpy(), p.opp_index.to_numpy()
    opp_orb_denom = p.opp_oreb + p.dreb
    orb_denom = p.oreb + p.opp_dreb
    raw = np.column_stack((100 * (p.fgm + .5 * p.fg3m) / p.fga,
                           100 * p.tov / p.poss_team, 100 * p.oreb / orb_denom.where(orb_denom.gt(0)),
                           100 * p.fta / p.fga, 100 * (p.opp_fgm + .5 * p.opp_fg3m) / p.opp_fga,
                           100 * p.opp_tov / p.poss_opp,
                           100 * p.opp_oreb / opp_orb_denom.where(opp_orb_denom.gt(0)),
                           100 * p.dreb / opp_orb_denom.where(opp_orb_denom.gt(0)),
                           100 * p.opp_fta / p.opp_fga)).round(1)
    priors = np.array([nat.avg_efg, nat.avg_tov, nat.avg_orb, nat.avg_ftr, nat.avg_efg, nat.avg_tov,
                       nat.avg_orb, 100 - nat.avg_orb, nat.avg_ftr])
    anchors = priors.copy()
    anchors[7] = nat.avg_orb
    opponent_columns = [4, 5, 6, 8, 0, 1, 2, 2, 3]
    site = np.column_stack([p.site.map(SITE_FACTOR)] * 4 + [p.site.map(DEF_FACTOR)] * 5)
    weights = np.where(np.isfinite(raw), p.poss_game.to_numpy()[:, None], 0.)
    numerator = np.nan_to_num(raw, nan=0.) * weights * site * anchors
    denominator = sums(team, weights, n) + shrinkage
    adj = np.tile(priors, (n, 1))
    for turn in range(1, 751):
        ratio = numerator / adj[opp][:, opponent_columns]
        new = (sums(team, ratio, n) + shrinkage * priors) / denominator
        delta = float(np.max(np.abs(adj - new)))
        adj = new
        if delta < FACTOR_TOL:
            return adj, turn, delta
    raise ValueError(f"Four-factor estimation failed to converge: max delta {delta:.5g}")


def schedule(t, p, side, nat):
    # HCA is the home-side residual after removing the difference in cutoff AdjEM and mean tempo.
    hr = p[p.is_home & p.site.ne("neutral")]
    em = t.adj_em
    tempo = t.adj_tempo
    expected = ((hr.team_id.map(em) - hr.opp_id.map(em)) *
                (hr.team_id.map(tempo) + hr.opp_id.map(tempo)) / 200)
    hca = float((hr.final_points - hr.opp_pts - expected).mean()) if len(hr) else 1.85

    def neutral_margin(a, b):
        a_pace = a.map(t.adj_tempo)
        b_pace = b.map(t.adj_tempo)
        pace = 2 * a_pace * b_pace / (a_pace + b_pace)
        eff_a = a.map(t.adj_o) * b.map(t.adj_d)
        eff_b = b.map(t.adj_o) * a.map(t.adj_d)
        return (eff_a - eff_b) * pace / (100 * nat.avg_ortg)

    audit = side[side.is_home & side.team_id.isin(t.index) & side.opp_id.isin(t.index)]
    known_site = audit[audit.neutral_site.notna()]
    margin = neutral_margin(known_site.team_id, known_site.opp_id) + hca * known_site.site.ne("neutral")
    residual = known_site.final_points - known_site.opp_pts - margin.round(1)
    sigma = float(residual.std(ddof=1)) if residual.count() >= 2 else 11.08
    assert np.isfinite(hca) and np.isfinite(sigma) and sigma > 0
    schedule_rows = side[side.team_id.isin(t.index) & side.opp_id.isin(t.index) & side.neutral_site.notna()].copy()
    shift = schedule_rows.site.map({"home": 1, "away": -1, "neutral": 0})
    schedule_rows["sos_win_pct"] = expit((1.5 * shift - schedule_rows.opp_id.map(em)) / 10)
    bubble_rank = min(45, len(t))
    bubble = t.sort_values(["adj_em", "team_id"], ascending=[False, True]).iloc[bubble_rank - 1].name
    neutral = neutral_margin(pd.Series(bubble, index=schedule_rows.index), schedule_rows.opp_id)
    schedule_rows["wab_game"] = (schedule_rows.final_points > schedule_rows.opp_pts) - ndtr((neutral + hca * shift) / sigma)
    return schedule_rows.groupby("team_id").agg(sos_win_pct=("sos_win_pct", "mean"), wab=("wab_game", "sum"),
                                                schedule_games=("game_id", "size")), {
                                                    "cutoff_hca": hca, "cutoff_sigma": sigma,
                                                    "hca_games": len(hr), "sigma_games": int(residual.count()),
                                                    "wab_bubble_rank": bubble_rank, "wab_bubble_team_id": bubble}


def zscore(series):
    return (series - series.mean()) / series.std(ddof=0) if series.std(ddof=0) > 0 else np.nan


def build_season(games, boxes, members, cutoff, admin, corroborated, fixed):
    """The pure end-to-end rating and static entrant-feature path."""
    audit, eligible, side, p = scope(games, boxes, cutoff, admin, corroborated)
    y = int(games.season.iloc[0])
    ids = sorted(p.team_id.unique())
    assert ids and set(ids) <= members.keys()
    ix = {team: i for i, team in enumerate(ids)}
    p["team_index"], p["opp_index"] = p.team_id.map(ix), p.opponent_id.map(ix)
    nat = national(p)
    assert all(np.isfinite(v) and v > 0 for v in vars(nat).values())
    for field, value in vars(nat).items():
        setattr(nat, field, round(value, 4))
    avg_games = len(p) / len(ids)
    shrinkage = max(150., min(300., 300 - 6.25 * avg_games))
    freeze = int(max(4, min(20, avg_games / 2)))
    rat, turns, rating_delta = iteration(p, nat, ids, cutoff, shrinkage, freeze)
    ff, ff_turns, ff_delta = factors(p, nat, len(ids), shrinkage)
    t = pd.DataFrame(rat, index=pd.Index(ids, name="team_id"), columns=["adj_o", "adj_d", "adj_tempo"])
    t["adj_em"] = t.adj_o - t.adj_d
    t = t.join(pd.DataFrame(ff, index=t.index, columns=FACTOR_NAMES))
    for metric, asc in (("adj_em", False), ("adj_o", False), ("adj_d", True), ("adj_tempo", False)):
        t[f"rank_{metric}"] = t[metric].rank(method="min", ascending=asc)
        t[f"{metric}_z"] = zscore(t[metric]) * (-1 if asc else 1)
    t["is_reclassifying"] = t.index.map(members)
    schedule_values, schedule_diag = schedule(t, p, side, nat)
    t = t.join(schedule_values)
    t["sos_rank"] = t.sos_win_pct.rank(method="min")
    t["wab_z"] = zscore(t.wab)
    both = pd.concat([eligible.loc[eligible.d1_home, "home_team_id"], eligible.loc[eligible.d1_away, "away_team_id"]])
    t["games_played"] = both.value_counts()
    t["eligible_d1_games"] = side.groupby("team_id").size()
    t["paired_box_games"] = p.groupby("team_id").size()
    t["paired_box_coverage"] = t.paired_box_games / t.eligible_d1_games
    shots = side[side.shooting_valid].groupby("team_id")[["ftm", "fta"]].sum()
    t["shooting_box_games"] = side[side.shooting_valid].groupby("team_id").size()
    t["shooting_coverage"] = t.shooting_box_games / t.eligible_d1_games
    t["ft_pct"] = (shots.ftm / shots.fta.replace(0, np.nan)).where(t.shooting_coverage.ge(MIN_BOX_FRACTION))
    g = side[["season", "game_id", "team_id", "opp_id", "game_date", "fga", "final_points", "opp_pts"]].rename(
        columns={"final_points": "pts"})
    g = g.merge(p[SIDES + ["opp_fga", "poss_game"]].rename(columns={"poss_game": "possessions"}),
                on=SIDES, how="left", validate="one_to_one")
    t.insert(0, "season", y)
    form = snap.game_form(g, t.reset_index()[KEY + ["adj_em"]]).set_index("team_id").drop(columns="season")
    t = t.join(form.rename(columns={"under10": "raw_under10", "form_recent10": "game_recent10_change"}))
    population = t[t.is_reclassifying.eq(False)]
    floor, roof, left, q1, q3, right, elite = geom.boundary(population)
    pace, em = t.adj_tempo, t.adj_em
    threshold = np.where(pace <= q1, roof + (floor - roof) * (pace - left) / (q1 - left),
                         np.where(pace < q3, floor, floor + (roof - floor) * (pace - q3) / (right - q3)))
    t["inside_trapezoid"] = (pace.between(left, right) & em.ge(threshold) & em.le(roof)).astype(float).where(
        t.is_reclassifying.eq(False))
    snapshot = t.reset_index()
    entrant = fixed.merge(snapshot.drop(columns="is_reclassifying"), on=KEY, validate="one_to_one", how="left")
    if entrant.adj_em.isna().any():
        raise ValueError(f"Missing rated entrant in {y}")
    entrant["log_seed"] = np.log(entrant.tournament_seed)
    diagnostics = dict(season=y, selection_date=cutoff, rated_d1=len(t), eligible_d1_games=side.game_id.nunique(),
                       normalization_games=p.game_id.nunique(), normalization_sides=len(p),
                       neutral_normalizer_games=p[p.site.eq("neutral")].game_id.nunique(),
                       box_neutral_only_games=p[p.neutral_box_only].game_id.nunique(),
                       last_normalizer_game_date=p.game_date.max(), regulation_duration_fallback_sides=int(p.duration_fallback.sum()),
                       member_count=len(members), active_member_count=t.shape[0],
                       trapezoid_population=len(population), trapezoid_elite_count=elite, trapezoid_min_em=floor,
                       trapezoid_max_em=roof, trapezoid_left_top=left, trapezoid_left_bottom=q1,
                       trapezoid_right_bottom=q3, trapezoid_right_top=right, shrinkage_possessions=shrinkage,
                       efficiency_iterations=turns, efficiency_last_change=rating_delta, freeze_iteration=freeze,
                       four_factor_iterations=ff_turns, four_factor_last_change=ff_delta, **vars(nat), **schedule_diag)
    return snapshot, entrant, audit, side, diagnostics
