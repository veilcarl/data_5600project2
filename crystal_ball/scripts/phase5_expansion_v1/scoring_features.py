"""Publish game, coverage and team-season Kill Shot outputs under the strict mask."""
import collections

import numpy as np
import pandas as pd

from paths import DEVELOPMENT, RAW, RESULTS, digest, paragraphs, team_index, write_csv, write_json
from common import publish

DIR = RAW/"scoring"


def csv(path, frame):
    publish(path, frame.to_csv(index=False, lineterminator="\n",float_format="%.8g").encode())


def summarize(frame, keys):
    out = frame.groupby(keys,sort=True,dropna=False).agg(
        games=("game_id","size"), valid_games=("valid","sum"), invalid_games=("invalid","sum"),
        quarantined_games=("quarantined","sum"),missing_games=("missing","sum"),
        known_poss_games=("poss","count"),valid_poss_games=("valid_poss","count"),
        known_possessions=("poss","sum"),valid_possessions=("valid_poss","sum"),
    ).reset_index()
    out["game_coverage"]=out.valid_games/out.games
    out["possession_input_game_coverage"]=out.known_poss_games/out.games
    out["known_possession_coverage"]=out.valid_possessions/out.known_possessions.replace(0,np.nan)
    # Give no credit to unknown possessions. Impute their denominator at each group's
    # observed mean only for coverage gating; rate numerators use observed pairs.
    out["valid_possession_coverage"]=out.known_possession_coverage*out.possession_input_game_coverage
    out["dual_90_eligible"]=(out.game_coverage>=.90)&(out.valid_possession_coverage>=.90)&(
        out.possession_input_game_coverage>=.90)
    return out


def side_rows(games, home):
    own, opp=("home","away") if home else ("away","home")
    side=games[["season","game_id","date","provider","selected_source","replay_status","strict_include","poss"]].copy()
    side["team_id"]=games[f"{own}_team_id"]
    side["opponent_id"]=games[f"{opp}_team_id"]
    side["site"]=np.where(games.venue.eq("neutral"),"neutral",own)
    side["generated"]=games[f"{own}_kill_shots"]
    side["conceded"]=games[f"{opp}_kill_shots"]
    side["max_run"]=games[f"{own}_max_run"]
    side["max_run_allowed"]=games[f"{opp}_max_run"]
    side["period_reset_generated"]=games[f"{own}_period_reset"]
    return attach_coverage(side)


def attach_coverage(frame):
    for state in ("valid","invalid","quarantined","missing"):
        frame[state]=frame.replay_status.eq(state)
    frame["valid_poss"]=frame.poss.where(frame.valid)
    return frame


def team_features(side, coverage):
    keys=["season","team_id"]
    valid=side[side.valid].copy()
    valid["game_generated"]=valid.generated.gt(0)
    valid["game_conceded"]=valid.conceded.gt(0)
    valid["paired_generated"]=valid.generated.where(valid.valid_poss.notna())
    valid["paired_conceded"]=valid.conceded.where(valid.valid_poss.notna())
    totals=valid.groupby(keys).agg(kill_shots_generated=("generated","sum"),kill_shots_conceded=("conceded","sum"),
                max_run=("max_run","max"),max_run_allowed=("max_run_allowed","max"),
                games_generated=("game_generated","sum"),games_conceded=("game_conceded","sum"),
                paired_generated=("paired_generated","sum"),paired_conceded=("paired_conceded","sum"),
                period_reset_generated=("period_reset_generated","sum")).reset_index()
    recent=side.sort_values(["season","team_id","date","game_id"]).groupby(keys).tail(5)
    recent_summary=recent.groupby(keys).agg(recent_games=("game_id","size"),recent_valid_games=("valid","sum"),
                recent_generated=("generated",lambda n:n.sum(min_count=1)),
                recent_conceded=("conceded",lambda n:n.sum(min_count=1))).reset_index()
    out=coverage.merge(totals,on=keys,how="left",validate="one_to_one").merge(recent_summary,on=keys,validate="one_to_one")
    n=out.valid_games.replace(0,np.nan)
    p=out.valid_possessions.replace(0,np.nan)
    out["kill_shot_margin"]=out.kill_shots_generated-out.kill_shots_conceded
    for stat in ("generated","conceded","margin"):
        source=f"kill_shots_{stat}" if stat!="margin" else "kill_shot_margin"
        out[f"{stat}_per_game"]=out[source]/n
    out["generated_per_100_possessions"]=100*out.paired_generated/p
    out["conceded_per_100_possessions"]=100*out.paired_conceded/p
    out["margin_per_100_possessions"]=out.generated_per_100_possessions-out.conceded_per_100_possessions
    out["pct_games_generated"]=100*out.games_generated/n
    out["pct_games_conceded"]=100*out.games_conceded/n
    recent_n=out.recent_valid_games.where(out.recent_valid_games==out.recent_games).replace(0,np.nan)
    out["recent_generated_per_game"]=out.recent_generated/recent_n
    out["recent_conceded_per_game"]=out.recent_conceded/recent_n
    out["opponent_adjusted_generated_per_100"]=np.nan
    out["opponent_adjusted_conceded_per_100"]=np.nan
    return out


def main():
    games=pd.concat([pd.read_csv(DIR/f"replay/{y}.csv",dtype={"game_id":str,"provider_game_id":str,
        "home_team_id":str,"away_team_id":str}) for y in DEVELOPMENT],ignore_index=True)
    cutoff=pd.read_csv(RAW/"cutoff/eligibility.csv",usecols=["game_id","strict_include","reason"],dtype={"game_id":str})
    games=games.merge(cutoff,on="game_id",validate="one_to_one")
    games["poss"]=games["possessions"].where(games.possessions.gt(0))
    assert len(games)==81926 and games.loc[~games.replay_status.eq("valid"),"home_kill_shots"].isna().all()
    strict=attach_coverage(games[games.strict_include].copy())
    conf=team_index()
    sides=pd.concat([side_rows(games,True),side_rows(games,False)],ignore_index=True)
    sides["conference"]=[conf.get((y,t)) or "unmapped" for y,t in zip(sides.season,sides.team_id)]
    sides["opponent_conference"]=[conf.get((y,t)) or "unmapped" for y,t in zip(sides.season,sides.opponent_id)]
    scope=sides[sides.strict_include].copy()
    per_team=summarize(scope,["season","team_id"])
    features=team_features(scope,per_team)
    features.insert(2,"conference",[conf.get((y,t)) or "unmapped" for y,t in zip(features.season,features.team_id)])
    season=summarize(strict,["season"])
    assert not season.dual_90_eligible.any(), "Review season-wide adjustment eligibility before proceeding"
    features["opponent_adjustment_status"]="withheld_no_season_meets_dual_90"
    csv(DIR/"game_scoring_coverage.csv", games)
    csv(DIR/"team_kill_shot_features.csv",features)
    csv(DIR/"team_kill_shot_coverage.csv",per_team)
    summary_paths=[]
    for dim in ("conference","opponent_id","opponent_conference","site","provider"):
        path=DIR/f"coverage_by_{dim}.csv"
        csv(path,summarize(scope,["season",dim]))
        summary_paths.append(path)
    csv(RESULTS/"scoring_season_coverage.csv",season)
    csv(RESULTS/"scoring_legacy_date_coverage.csv",summarize(attach_coverage(games.copy()),["season"]))
    fail=collections.Counter()
    for r in games.itertuples():
        for snapshot, reasons in (("selected",r.failure),("live",r.live_failure),("archive",r.archive_failure)):
            if isinstance(reasons,str):
                for reason in reasons.split("|"):
                    fail[(r.season,snapshot,reason)]+=1
    write_csv(RESULTS/"scoring_failures.csv",[dict(season=y,snapshot=s,failure=k,games=n)
              for (y,s,k),n in sorted(fail.items())])
    snapshots = []
    for y, group in games.groupby("season"):
        for label in ("live","archive"):
            counts=group[f"{label}_status"].value_counts()
            selected=group.selected_source.isin([label,"both_agree"])
            snapshots.append(dict(season=y,snapshot=label,games=len(group),available=int(len(group)-counts.get("unavailable",0)),
                valid=int(counts.get("valid",0)),invalid=int(counts.get("invalid",0)),missing=int(counts.get("missing",0)),
                selected=int(selected.sum())))
    write_csv(RESULTS/"scoring_snapshot_coverage.csv",snapshots)
    files=[DIR/"game_scoring_coverage.csv",DIR/"team_kill_shot_features.csv",DIR/"team_kill_shot_coverage.csv",*summary_paths]
    write_json(RESULTS/"kill_shot_replay_manifest.json",dict(
        raw_and_outputs={str(p.relative_to(RAW)):digest(p) for p in files},
        season_batches=[paragraphs(DIR/f"replay/{y}.json") for y in DEVELOPMENT],
        prior_identity_conflicts_sha256=digest(DIR/"prior_numeric_conflicts.csv"),
        strict_cutoff_sha256=digest(RAW/"cutoff/eligibility.csv"),local_only=True,game_rows=len(games),
        team_rows=len(features),team_seasons_dual_90=int(features.dual_90_eligible.sum()),
        season_dual_90=int(season.dual_90_eligible.sum()),recent_window_games=5,
        run="maximal uninterrupted points >= 10, across period boundaries, with period-reset sensitivity",
        possession_coverage="valid observed possessions / all known possessions, scaled by the known-possession game fraction"))


if __name__=="__main__":
    main()
