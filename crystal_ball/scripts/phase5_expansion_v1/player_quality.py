"""Build strict-cutoff player quality, starter and prior-history features."""
from collections import Counter

import numpy as np
import pandas as pd

from paths import DEVELOPMENT, GAMES, OLD, RAW, ROOT, RESULTS, digest, is_true, write_csv, write_json
from build_player_features import check_stats
from scoring_features import csv
from team_boxes import DEST as TEAM_BOXES

DEST=RAW/"player"
SIDE=["game_id","team_id"]
SHOOT={"fg_made":"fgm","fg_attempted":"fga","fg3_made":"fg3m","fg3_attempted":"fg3a","ft_made":"ftm","ft_attempted":"fta"}
STRENGTHS=(100,200,400)


def fraction(num, den):
    return num/den if den>0 else None


def shrink(rate, minutes, baseline, strength=200):
    return (minutes*rate+strength*baseline)/(minutes+strength)


def qualify(minutes, available_individual_minutes, threshold=.20):
    return (available_individual_minutes>0) & (minutes>=threshold*available_individual_minutes)


def weighted_quality(group, field="pq200"):
    return fraction((group[field]*group.minutes).sum(),group.minutes.sum())


def above_quality(pq, baseline, minutes):
    return (pq-baseline).clip(lower=0)*minutes/40


def gate(game_cov, minute_cov, threshold=.90):
    return game_cov>=threshold and minute_cov>=threshold


def load_boxes(year, scope):
    ids={"game_id":str,"team_id":str,"opponent_id":str,"home_team_id":str,"away_team_id":str,
         "player_id":str,"espn_athlete_id":str}
    players=pd.read_csv(OLD/f"macfax/player_boxes/{year}.csv.gz",dtype=ids)
    team=pd.read_csv(TEAM_BOXES/f"{year}.csv.gz",dtype=ids)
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
    csv(DEST/f"quarantine/{year}_rows.csv",failures)
    predicates=["box_present","minutes_close","points_close","shooting_close","row_ok","id_ok","identity_ok","general","nonstarter"]
    rejected=all_sides.loc[~all_sides.general,SIDE+predicates].copy()
    rejected.insert(0,"season",year)
    csv(DEST/f"quarantine/{year}_sides.csv",rejected)
    return all_sides,players.merge(all_sides[SIDE+["general","nonstarter"]],on=SIDE,validate="many_to_one"),len(failures)


def scope_frames():
    dtypes={"game_id":str,"team_id":str,"opp_id":str}
    cutoff=pd.read_csv(RAW/"cutoff/eligibility.csv",dtype=dtypes,usecols=["game_id","strict_include"])
    games=pd.read_csv(GAMES,dtype=dtypes,usecols=["season","game_id","team_id","opp_id","game_date","period_count","went_to_ot","pts"])
    games=games.merge(cutoff[cutoff.strict_include],on="game_id",validate="many_to_one")
    continu=pd.read_csv(ROOT/"data/raw/roster_team_games.csv",dtype=dtypes)
    continu=continu.loc[continu.season.eq(2020),["season","game_id","team_id","game_date","periods"]]
    others=continu.rename(columns={"team_id":"opp_id"})[["game_id","opp_id"]]
    continu=continu.merge(others,on="game_id",validate="many_to_many")
    continu=continu[continu.opp_id.ne(continu.team_id)]
    p=pd.read_csv(OLD/"macfax/player_boxes/2020.csv.gz",dtype=dtypes,
                  usecols=SIDE+["team_score"]).drop_duplicates()
    box=pd.read_csv(TEAM_BOXES/"2020.csv.gz",dtype=dtypes,usecols=SIDE+["pts"])
    points=p.set_index(SIDE).team_score.combine_first(box.set_index(SIDE).pts).rename("pts").reset_index()
    continu=continu.rename(columns={"periods":"period_count"}).merge(points,on=SIDE,how="left",validate="one_to_one")
    continu=continu.assign(went_to_ot=continu.period_count.gt(2))
    frames=pd.concat([games,continu],ignore_index=True).rename(columns={"game_date":"date","pts":"final_points"})
    frames["expected_individual_min"]=(40+5*(frames.period_count-2)).where(
        frames.period_count.ge(2)&frames.went_to_ot.map(is_true).eq(frames.period_count.gt(2)))
    if frames.duplicated(["season",*SIDE]).any():
        raise ValueError("Ambiguous game-side denominators")
    return {int(y):g.drop(columns=["season","period_count","went_to_ot","strict_include"])
            for y,g in frames.groupby("season")}


def build_season(year, scope):
    sides, players, failures=load_boxes(year,scope)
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


def player_origin(row, prior):
    if prior is None or row.espn_athlete_id not in prior.index:
        return "no_observed_prior_d1_player"
    match=prior.loc[row.espn_athlete_id]
    if match.local_ids!=frozenset([row.player_id]) or len(match.teams)!=1:
        return "ambiguous_prior_identity_or_team"
    return "returning" if row.team_id in match.teams else "transfer"


def quality_row(group):
    fields=dict(best_pq1=None, best_pq200=None,second_best_pq200=None,top_three_mean_pq200=None,
               rotation_weighted_pq200=None,top_eight_weighted_pq200=None,cast_weighted_pq200=None,
               star_minus_cast_pq200=None,pq200_minute_weighted_sd=None,effective_productive_rotation=None,
               best_pq100=None,best_pq400=None,rotation_weighted_true_shooting=None)
    qual=group[group.rotation_qualified].sort_values(["pq200","minutes","player_id"],ascending=[False,False,True])
    if qual.empty:
        return fields
    mean=weighted_quality(qual)
    cast=weighted_quality(qual.iloc[1:])
    total=qual.above_baseline_value.sum()
    square=qual.above_baseline_value.pow(2).sum()
    ts=qual[qual.true_shooting.notna()]
    fields.update(best_pq1=qual.pq1.max(),best_pq200=qual.iloc[0].pq200,
        second_best_pq200=qual.iloc[1].pq200 if len(qual)>1 else None,
        top_three_mean_pq200=qual.head(3).pq200.mean() if len(qual)>=3 else None,
        rotation_weighted_pq200=mean,top_eight_weighted_pq200=weighted_quality(
            group.sort_values(["minutes","player_id"],ascending=[False,True]).head(8)),
        cast_weighted_pq200=cast,star_minus_cast_pq200=qual.iloc[0].pq200-cast if cast is not None else None,
        pq200_minute_weighted_sd=np.sqrt(((qual.pq200-mean)**2*qual.minutes).sum()/qual.minutes.sum()),
        effective_productive_rotation=fraction(total**2,square),best_pq100=qual.pq100.max(),
        best_pq400=qual.pq400.max(),rotation_weighted_true_shooting=weighted_quality(ts,"true_shooting"))
    return fields


def continuity(group, prev_group, eligible, prior_team_eligible):
    result=dict(returning_value_share=None,transfer_value_share=None,unobserved_or_ambiguous_value_share=None,
                previous_above_baseline_value_retained_share=None,continuity_status="coverage_or_identity_unverified",
                prior_team_dual_90=prior_team_eligible)
    if not eligible:
        return result
    value=group.groupby("origin").above_baseline_value.sum()
    total=value.sum()
    known=sum(value.get(k,0) for k in ("returning","transfer"))
    result["unobserved_or_ambiguous_value_share"]=fraction(total-known,total)
    if total>0 and (total-known)/total<=.10:
        result["returning_value_share"]=fraction(value.get("returning",0),total)
        result["transfer_value_share"]=fraction(value.get("transfer",0),total)
        result["continuity_status"]="verified_observed_origins_with_unknown_share_at_most_10pct"
    elif total<=0:
        result["continuity_status"]="zero_above_baseline_value"
    else:
        result["continuity_status"]="unknown_origin_above_10pct"
    if prior_team_eligible:
        returned=set(group.loc[group.origin.eq("returning"),"espn_athlete_id"])
        result["previous_above_baseline_value_retained_share"]=fraction(
            prev_group.loc[prev_group.espn_athlete_id.isin(returned),"above_baseline_value"].sum(),
            prev_group.above_baseline_value.sum())
    return result


def main():
    scopes=scope_frames()
    national, feature_tables, coverage_tables = [], [], []
    prev = None
    for year in range(2005,2022):
        covers,groups,bench,history,audit=build_season(year,scopes[year])
        if prev:
            prev_cover,prev_groups,prev_history,prev_audit=prev
            prior_ready=gate(prev_audit["general_games"]/prev_audit["games"],
                             prev_audit["valid_minutes"]/prev_audit["possible_minutes"])
            groups["origin"]=[player_origin(r,prev_history) for r in groups.itertuples()]
        else:
            prior_ready=False
            groups["origin"]="prior_history_unavailable"
            prev_groups=groups.iloc[:0]
            prev_cover=covers.iloc[:0]
        national.append(dict(season=year,**audit,continuity_only=year==2020,prior_national_dual_90=prior_ready))
        teams=[]
        pindex=prev_cover.set_index("team_id")
        for r in covers.itertuples(index=False):
            current=groups[groups.team_id.eq(r.team_id)]
            prev_team=prev_groups[prev_groups.team_id.eq(r.team_id)]
            general=gate(r.general_game_cov,r.general_minute_cov)
            starter=gate(r.starter_game_cov,r.starter_minute_cov)
            prior_program=r.team_id in pindex.index and gate(pindex.at[r.team_id,"general_game_cov"],
                                                           pindex.at[r.team_id,"general_minute_cov"])
            data=quality_row(current)
            if not general:
                data=dict.fromkeys(data)
            b=bench.loc[r.team_id] if starter and r.team_id in bench.index else None
            data.update(true_nonstarter_minutes=b.minutes if b is not None else None,
                        true_nonstarter_points=b.points if b is not None else None,
                        true_nonstarter_pq1_per40=fraction(40*b.num,b.minutes) if b is not None else None)
            data.update(continuity(current,prev_team,general and prior_ready,prior_program))
            data.update({f"qualified_at_{int(t*100)}pct":int(qualify(current.minutes,
                         current.rotation_minutes_available,t).sum()) if general else None for t in (.15,.20,.25)})
            teams.append(dict(season=year,team_id=r.team_id,general_dual_90=general,starter_dual_90=starter,
                              prior_national_dual_90=prior_ready,national_pq1=audit["baseline"],**data))
        for threshold in (80,90,95):
            for label in ("general","starter"):
                covers[f"{label}_dual_{threshold}"]=(covers[f"{label}_game_cov"].ge(threshold/100)&
                                                    covers[f"{label}_minute_cov"].ge(threshold/100))
        csv(DEST/f"inputs/{year}.csv",groups)
        coverage_tables.append(covers)
        if year in DEVELOPMENT:
            feature_tables.append(pd.DataFrame(teams))
        prev=(covers,groups,history,audit)
        print(year,audit["general_games"],audit["starter_games"],flush=True)
    cov=pd.concat(coverage_tables,ignore_index=True)
    features=pd.concat(feature_tables,ignore_index=True)
    csv(DEST/"team_player_quality_coverage.csv",cov)
    csv(DEST/"team_player_quality_features.csv",features)
    write_csv(RESULTS/"player_quality_national_coverage.csv",national)
    reference=[f"{label}_dual_{k}" for label in ("general","starter") for k in (80,90,95)]
    summary=cov.groupby("season").agg(teams=("team_id","nunique"),**{f:(f,"sum") for f in reference}).reset_index()
    csv(RESULTS/"player_quality_gate_sensitivity.csv",summary)
    assert not features.duplicated(["season","team_id"]).any() and 2020 not in set(features.season)
    write_json(RESULTS/"player_quality_manifest.json",dict(
        features=len(features),coverage_rows=len(cov),missing_on_failed_team_gates=True,
        strengths_minutes=STRENGTHS,rotation_quota=.20,rotation_sensitivity=[.15,.25],
        gates=[.80,.90,.95],cutoff_sha256=digest(RAW/"cutoff/eligibility.csv"),
        source_boxes={str(y):digest(OLD/f"macfax/player_boxes/{y}.csv.gz") for y in range(2005,2022)},
        eligibility="Same-side verified identity, stat arithmetic, minutes and points closure, six shooting totals; true nonstarters also require five verified positive-minute starters.",
        shrinkage_baseline="Minutes-weighted national PQ1 among eligible D1 player games from that season.",
        above_baseline="Max(0, PQ200 minus eligible same-season national PQ1) times minutes/40.",
        origin="Prior-season eligible same D1 athlete identifier and corroborating local player identifier; unknown stays separate.",
        continuities="Dual 90 current and prior national coverage, unknown value at most 10% for origin shares; prior program dual 90 for retained value.",
        no_fitting=True))


if __name__=="__main__":
    main()
