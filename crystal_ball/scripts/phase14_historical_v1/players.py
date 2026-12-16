"""Date-parameterized PQ200 over the unchanged Phase 5 aggregate and validation kernels."""
import gzip
import io
from collections import defaultdict

import numpy as np
import pandas as pd

from common14 import AUDIT, CB, DEV, EXP, HIST, KEY, OLD, RAW, ROOT, flag, joined
from player_quality import SHOOT, SIDE, STRENGTHS, above_quality, check_stats, continuity, gate, player_origin, quality_row, qualify, shrink
from common import is_true

IDS={k:str for k in ("game_id","team_id","opp_id","opponent_id","player_id","espn_athlete_id")}
MAP={"pq_rotation":"rotation_weighted_pq200","pq_cast":"cast_weighted_pq200",
     "pq_depth":"effective_productive_rotation","pq_dispersion":"pq200_minute_weighted_sd",
     "pq_retained":"previous_above_baseline_value_retained_share"}
P=pd.IndexSlice

def add_duration(g):
    g=g.rename(columns={"game_date":"date","pts":"final_points"}).copy()
    g["expected_individual_min"]=(40+5*(g.period_count-2)).where(
        g.period_count.ge(2)&g.went_to_ot.map(is_true).eq(g.period_count.gt(2)))
    return g[["season","game_id","team_id","opp_id","date","final_points","expected_individual_min"]]

def prep_dev(games):
    cut=pd.read_csv(EXP/"cutoff/eligibility.csv",usecols=["game_id","strict_include"],dtype=IDS)
    exact=set(cut.loc[flag(cut.strict_include),"game_id"])
    scoped=games[games.game_id.isin(exact)].copy()
    # Read the year prefix first. No actual opponents or boxes from other roster-file seasons are decoded.
    with (ROOT/"data/raw/roster_team_games.csv").open() as handle:
        content=next(handle)+"".join(line for line in handle if line.startswith("2020,"))
    other=pd.read_csv(io.StringIO(content),usecols=["season","game_id","team_id","game_date","periods"],dtype=IDS)
    prior=other.rename(columns={"team_id":"opp_id"})[["game_id","opp_id"]]
    other=other.merge(prior,on="game_id",validate="many_to_many")
    other=other[other.opp_id.ne(other.team_id)]
    p=pd.read_csv(OLD/"macfax/player_boxes/2020.csv.gz",usecols=SIDE+["team_score"],dtype=IDS).drop_duplicates()
    t=pd.read_csv(EXP/"team_boxes/2020.csv.gz",usecols=SIDE+["pts"],dtype=IDS)
    pts=p.set_index(SIDE).team_score.combine_first(t.set_index(SIDE).pts).rename("pts").reset_index()
    other=other.rename(columns={"periods":"period_count"}).merge(pts,on=SIDE,how="left",validate="one_to_one")
    other["went_to_ot"]=other.period_count.gt(2)
    return add_duration(pd.concat([scoped,other],ignore_index=True))

def load_previous(year):
    return (pd.read_csv(OLD/f"macfax/player_boxes/{year}.csv.gz",dtype=IDS),
            pd.read_csv(EXP/f"team_boxes/{year}.csv.gz",dtype=IDS))

def derive(scopes,fetch):
    rows=[]
    totals=[]
    prev=None
    for y,scope in scopes.groupby("season",sort=True):
        player,team=fetch(y)
        cover,groups,bench,history,audit=build_season(y,scope.drop(columns="season"),player,team)
        if prev:
            prev_cover,prev_groups,prev_history,prev_audit=prev
            prior_ready=gate(prev_audit["general_games"]/prev_audit["games"],
                             prev_audit["valid_minutes"]/prev_audit["possible_minutes"])
            groups["origin"]=[player_origin(r,prev_history) for r in groups.itertuples()]
        else:
            prior_ready=False
            groups["origin"]="prior_history_unavailable"
            prev_groups=groups.iloc[:0]
            prev_cover=covers_empty(cover)
        totals.append(dict(season=y,prior_national_dual_90=prior_ready,**audit))
        index=prev_cover.set_index("team_id")
        players_by_team={team:g for team,g in groups.groupby("team_id")}
        previous_by_team={team:g for team,g in prev_groups.groupby("team_id")}
        for r in cover.itertuples(index=False):
            current=players_by_team.get(r.team_id,groups.iloc[:0])
            before=previous_by_team.get(r.team_id,prev_groups.iloc[:0])
            normal=gate(r.general_game_cov,r.general_minute_cov)
            prior_program=r.team_id in index.index and gate(index.at[r.team_id,"general_game_cov"],
                                                            index.at[r.team_id,"general_minute_cov"])
            quality=quality_row(current)
            if not normal:
                quality=dict.fromkeys(quality)
            quality.update(continuity(current,before,normal and prior_ready,prior_program))
            row=dict(season=y,team_id=r.team_id,general_dual_90=normal,
                     prior_national_dual_90=prior_ready,prior_team_dual_90=prior_program,
                     game_coverage=r.general_game_cov,minute_coverage=r.general_minute_cov,
                     continuity_status=quality["continuity_status"])
            # Match the precision of the pinned Phase 5 CSV before numerical parity checks.
            for col,key in MAP.items():
                val=quality[key]
                row[col]=float("%.8g"%val) if val is not None and pd.notna(val) else np.nan
            rows.append(row)
        prev=(cover,groups,history,audit)
    return pd.DataFrame(rows),pd.DataFrame(totals)

def covers_empty(cover):
    return cover.iloc[:0]


# Phase 5 expansion kernels with paths passed explicitly and prior quarantine writes removed.
def load_boxes(year, scope, players, team):
    if players.duplicated(["game_id","player_id"]).any() or team.duplicated(SIDE).any():
        raise ValueError(f"Duplicate box keys in {year}")
    team=team.merge(scope,on=SIDE,how="inner",validate="one_to_one",suffixes=("","_scope"))
    match=(team.game_date.eq(team.date)&team.opponent_id.eq(team.opp_id)&team.pts.eq(team.final_points))
    team.loc[~match,list(SHOOT.values())]=np.nan
    players=players.merge(scope,on=SIDE,how="inner",validate="many_to_one")
    players["dnp_flag"]=players.did_not_play.map(is_true)
    players["starter_flag"]=players.starter.map(is_true)
    players["id_ok"]=(players.player_id.notna()&players.espn_athlete_id.notna()&players.display_name.notna())
    map_count=players.groupby("player_id").espn_athlete_id.transform("nunique")
    reverse_count=players.groupby("espn_athlete_id").player_id.transform("nunique")
    players["id_ok"] &= map_count.eq(1)&reverse_count.eq(1)
    players["row_ok"]=check_stats(players)&players.minutes.le(players.expected_individual_min+1)&(
        ~players.dnp_flag | ~players.starter_flag)
    players["game_identity_ok"]=(players.game_date.eq(players.date)&players.opponent_id.eq(players.opp_id)&
                                 players.team_score.eq(players.final_points))
    players["num"]=(players.points+players.rebounds+players.assists+players.steals+players.blocks
                     -players.fg_attempted+players.fg_made-players.ft_attempted+players.ft_made-players.turnovers)
    players["verified_starter"]=(players.starter_flag & ~players.dnp_flag & players.minutes.gt(0))
    pending=players.groupby(SIDE).agg(row_ok=("row_ok","all"),id_ok=("id_ok","all"),identity_ok=("game_identity_ok","all"),
            starters=("verified_starter","sum"),minute_total=("minutes","sum"),point_total=("points","sum"),
            **{col:(col,"sum") for col in SHOOT}).reset_index()
    all_sides=scope.merge(pending,on=SIDE,how="left",validate="one_to_one")
    all_sides=all_sides.merge(team[SIDE+list(SHOOT.values())],on=SIDE,how="left",validate="one_to_one")
    all_sides["box_present"]=all_sides.minute_total.notna()
    all_sides["minutes_close"]=(all_sides.minute_total-5*all_sides.expected_individual_min).abs().le(5)
    all_sides["points_close"]=all_sides.point_total.eq(all_sides.final_points)
    all_sides["shooting_close"]=all_sides.fga.gt(0)&all_sides[list(SHOOT)].set_axis(
        list(SHOOT.values()),axis=1).eq(all_sides[list(SHOOT.values())]).all(axis=1)
    general=(all_sides.row_ok.eq(True)&all_sides.id_ok.eq(True)&all_sides.identity_ok.eq(True)&all_sides.minutes_close
             &all_sides.points_close&all_sides.shooting_close&all_sides.expected_individual_min.notna())
    all_sides["general"]=general
    all_sides["nonstarter"]=general&all_sides.starters.eq(5)
    all_sides["general_minutes"]=(5*all_sides.expected_individual_min).where(general,0)
    all_sides["nonstarter_minutes"]=(5*all_sides.expected_individual_min).where(all_sides.nonstarter,0)
    all_sides["possible_minutes"]=5*all_sides.expected_individual_min
    failures=players.loc[~(players.row_ok&players.id_ok&players.game_identity_ok),
        SIDE+["player_id","espn_athlete_id","row_ok","id_ok","game_identity_ok"]].copy()
    failures.insert(0,"season",year)
    return all_sides,players.merge(all_sides[SIDE+["general","nonstarter"]],on=SIDE,validate="many_to_one"),len(failures)


def build_season(year, scope, player, team):
    sides, players, failures=load_boxes(year,scope,player,team)
    cover=sides.groupby("team_id",as_index=False).agg(games=("game_id","size"),general_games=("general","sum"),
        starter_games=("nonstarter","sum"),possible_minutes=("possible_minutes","sum"),
        general_minutes=("general_minutes","sum"),starter_minutes=("nonstarter_minutes","sum"),
        unknown_period_games=("expected_individual_min",lambda x:x.isna().sum()))
    for label in ("general","starter"):
        cover[f"{label}_game_cov"]=cover[f"{label}_games"]/cover.games
        # Unverified game duration gets zero credit, and a regulation floor in the denominator.
        cover[f"{label}_minute_cov"]=cover[f"{label}_minutes"]/(cover.possible_minutes+200*cover.unknown_period_games)
    cover.insert(0,"season",year)
    usable=players[players.general&~players.dnp_flag&players.minutes.gt(0)]
    nonstarter=players[players.nonstarter&~players.verified_starter&~players.dnp_flag&players.minutes.gt(0)]
    bench=nonstarter.groupby("team_id").agg(minutes=("minutes","sum"),points=("points","sum"),num=("num","sum"))
    group=usable.groupby(["team_id","player_id","espn_athlete_id"],as_index=False).agg(
        minutes=("minutes","sum"),points=("points","sum"),numerator=("num","sum"),
        fga=("fg_attempted","sum"),fta=("ft_attempted","sum"),games=("game_id","nunique"))
    national=40*group.numerator.sum()/group.minutes.sum()
    group["pq1"]=40*group.numerator/group.minutes
    group["true_shooting"]=group.points/(2*(group.fga+.475*group.fta)).replace(0,np.nan)
    for strength in STRENGTHS:
        group[f"pq{strength}"]=shrink(group.pq1,group.minutes,national,strength)
    group["above_baseline_value"]=above_quality(group.pq200,national,group.minutes)
    group["rotation_minutes_available"]=group.team_id.map(cover.set_index("team_id").general_minutes)/5
    group["rotation_qualified"]=qualify(group.minutes,group.rotation_minutes_available)
    group.insert(0,"season",year)
    eligible_played=players[(players.general & players.id_ok)&players.minutes.gt(0)]
    observed=eligible_played.groupby("espn_athlete_id").agg(
        local_ids=("player_id",lambda z:frozenset(z)),teams=("team_id",lambda z:frozenset(z)))
    hist=dict(baseline=national,games=len(sides),general_games=int(sides.general.sum()),
              valid_minutes=int(cover.general_minutes.sum()),
              possible_minutes=int((cover.possible_minutes+200*cover.unknown_period_games).sum()),
              starter_games=int(sides.nonstarter.sum()),quarantined_player_rows=failures,players=len(group))
    return cover,group,bench,observed,hist

