"""Reconcile conference-tournament records and apply the common strict game mask."""
from collections import Counter, defaultdict
from datetime import date

from paths import DEVELOPMENT, RAW, REFERENCE, RESULTS, is_true, paragraphs, read_csv, write_csv, write_json
from kaggle_core import DEST, PAGE, crosswalk, metadata, on_day, source_rows

def tournament_graph(records, administrative=()):
    """Use oriented event edges and elimination continuity instead of date labels alone."""
    events=list(records)+list(administrative)
    if not events:
        return None, set()
    losses=Counter(e[1] for e in events)
    teams={t for e in events for t in e[:2]}
    if len(teams)!=len(events)+1 or max(losses.values())!=1:
        return None, teams
    champions=teams-set(losses)
    if len(champions)!=1:
        return None, teams
    champion=next(iter(champions))
    for winner,loser,day in events:
        if any(t==winner and lost_day<=day for _,t,lost_day in events):
            return None, teams
    return champion, teams


def main():
    game_facts={(r["season"],r["day_num"],r["winner_kaggle"],r["loser_kaggle"]):r
                for r in read_csv(DEST/"regular_game_facts.csv")}
    linked={(r["season"],r["compact_daynum"],r["winner_kaggle"],r["loser_kaggle"]):r
            for r in read_csv(DEST/"macfax_game_reconciliation.csv") if r["compact_daynum"]}
    games={r["game_id"]:r for r in read_csv(RAW/"scoring/game_scoring_coverage.csv")}
    cut={r["game_id"]:r for r in read_csv(RAW/"cutoff/eligibility.csv")}
    selectors={int(r["season"]):date.fromisoformat(r["selection_date"]) for r in cut.values()}
    xwalk=crosswalk()
    team_conferences={(int(r["Season"]),r["TeamID"]):r["ConfAbbrev"] for r in source_rows("MTeamConferences")}
    league_labels={r["ConfAbbrev"]:r["Description"] for r in source_rows("Conferences")}
    reference_teams={}
    from paths import OLD
    for r in read_csv(OLD/"processed/conference_team_status.csv"):
        reference_teams[int(r["season"]),r["team_id"]]=r
    strict_adj={(int(r["season"]),r["team_id"]):float(r["adj_em"]) for r in read_csv(RAW/"ratings/strict_rating_prototype.csv")}
    days=metadata()
    adjudication=paragraphs(REFERENCE/"conference_event_adjudications.json")
    extra=defaultdict(list)
    admin_rows=[]
    for y,league,w,l,local_day,source,provider in adjudication["no_contests"]:
        if provider:
            baseline=next(r for r in cut.values() if r["provider_game_id"]==provider)
            assert int(y)==int(baseline["season"])
            assert {xwalk[y,w],xwalk[y,l]}=={baseline["home_team_id"],baseline["away_team_id"]},provider
        assert all(team_conferences[y,k]==league for k in (w,l))
        day=(date.fromisoformat(local_day)-on_day(days[y],0)).days
        extra[y,league].append((w,l,day))
        admin_rows.append(dict(season=y,conference=league,local_date=local_day,advancing_team_id=xwalk[y,w],
                               eliminated_team_id=xwalk[y,l],provider_game_id=provider,source=source))
    vetted_bids={(y,league):(kid,source) for y,league,kid,source in adjudication["bids"]}
    provider_games, by_conf, by_team, season_stats=defaultdict(list),defaultdict(list),defaultdict(list),defaultdict(Counter)
    events,result,leagues=[],[],[]
    for r in source_rows("MConferenceTourneyGames"):
        year,league,day,w,l=(r[k] for k in ("Season","ConfAbbrev","DayNum","WTeamID","LTeamID"))
        y=int(year)
        key=(year,day,w,l)
        played=game_facts.get(key)
        mac=linked.get(key)
        when=on_day(days[y],day)
        known=bool(mac and is_true(mac["strict_include"]) and played)
        post=when>selectors[y]
        status="strict_verified_game" if known else "date_after_forecast" if post else "strict_match_or_completion_unverified"
        match=mac["game_id"] if mac else ""
        adm=bool(known and not post)
        if (w,l,int(day)) in extra[y,league] or (w,l) in {(z[0],z[1]) for z in extra[y,league]}:
            # The source result file usually excludes no-contests; preserve any administrative row separately.
            status,adm="verified_administrative_event",False
        member_ok=all(team_conferences.get((y,k))==league for k in (w,l))
        facts=dict(season=y,conference=league,day_num=int(day),date=str(when),
                 winner_kaggle=w,loser_kaggle=l,winner_id=xwalk.get((y,w),""),loser_id=xwalk.get((y,l),""),
                 margin=int(played["winner_score"])-int(played["loser_score"]) if played else None,
                 game_id=match,strict_admitted=adm,game_status=status,
                 membership_matches=member_ok)
        events.append(facts)
        provider_games[y,league].append(facts)
        c=season_stats[y]
        c["source_events"]+=1
        c["macfax_joined"]+=bool(match)
        c["strict_events"]+=adm
        c["membership_disagreements"]+=not member_ok
        c["source_score_available"]+=played is not None
        if status not in ("verified_administrative_event","date_after_forecast"):
            by_conf[y,league].append((w,l,int(day)))
            for kid,opp,own_won in [(w,l,True),(l,w,False)]:
                by_team[y,league,kid].append((facts,opp,own_won))
    active={(y,league) for (y,_),league in team_conferences.items() if league and league!="ind"}
    no_season, no_league, no_source=adjudication["known_no_season"]
    active.add((no_season,no_league))
    for y,league in sorted(active | set(provider_games)):
        champ,field=tournament_graph(by_conf[y,league],extra[y,league])
        officials=[r for (season,tid),r in reference_teams.items() if season==y and
                   (r["conference"],league) in (("Big Ten","big_ten"),("WCC","wcc"),("ACC","acc"),("Ivy","ivy"))
                   and is_true(r["won_tournament"])]
        official_champ=officials[0]["team_id"] if len(officials)==1 else ""
        if champ and official_champ:
            assert xwalk.get((y,champ))==official_champ,"Independent conference champion mismatch"
        status="played_graph_verified" if champ and not extra[y,league] else "graph_with_verified_administrative_edges" if champ else "recorded_results_incomplete" if field else "no_recorded_tournament"
        if not field and league=="ivy" and (y<=2016 or y==2021):
            status="known_no_tournament" if y<=2016 else "season_canceled"
        explicit_aq, aq_source=vetted_bids.get((y,league),("",""))
        if explicit_aq and champ!=explicit_aq:
            raise ValueError(f"Verified automatic-bid source disagrees with graph {y}:{league}")
        final_days=sorted([d for w,l,d in by_conf[y,league] if w==champ])
        leagues.append(dict(season=y,conference=league,conference_name=league_labels.get(league,""),status=status,
            played_rows=len(by_conf[y,league]),official_administrative_events=len(extra[y,league]),
            champion_id=xwalk.get((y,champ),""),champion_from_independent_pilot=bool(official_champ or explicit_aq),
            no_season_source=no_source if (y,league)==(no_season,no_league) else "",
            final_played_local_date=str(on_day(days[y],final_days[-1])) if champ and final_days else ""))
        for (season,kid),member in team_conferences.items():
            if season!=y or member!=league:
                continue
            tid=xwalk.get((y,kid))
            if not tid:
                continue
            entries=sorted(by_team[y,league,kid],key=lambda e:(e[0]["day_num"],e[0]["game_id"]))
            administrative=[e for e in extra[y,league] if kid in e[:2]]
            focus=[entry for entry in entries if entry[0]["strict_admitted"]]
            verified_coverage=bool(entries) and len(entries)==len(focus)
            if len(entries)>1 and entries[0][0]["day_num"]==entries[1][0]["day_num"]:
                opener="ambiguous_order"
            else:
                opener=("win" if entries[0][2] else "loss") if entries and entries[0][0]["strict_admitted"] else ""
            adjusted,signed_margins=[],[]
            for event,opp,won in focus:
                margin=event["margin"]*(1 if won else -1)
                signed_margins.append(margin)
                opp_id=xwalk.get((y,opp))
                poss=games[event["game_id"]]["poss"]
                if poss and opp_id and (y,opp_id) in strict_adj:
                    adjusted.append(100*margin/float(poss)+strict_adj[y,opp_id])
            independent=reference_teams.get((y,tid),{})
            participated=True if entries or administrative else False if status in (
                     "known_no_tournament","season_canceled","played_graph_verified","graph_with_verified_administrative_edges") else None
            final_local=date.fromisoformat(focus[-1][0]["date"]) if focus and verified_coverage else None
            result.append(dict(season=y,team_id=tid,conference=league,tournament_status=status,
                participation=participated,listed_played_games=len(entries) if entries else None,
                strict_played_games=len(focus) if entries else None,played_results_complete_in_strict=verified_coverage,
                first_played_game_result=opener,strict_wins=sum(e[2] for e in focus) if focus else None,
                strict_losses=sum(not e[2] for e in focus) if focus else None,
                played_wins_for_advancement=sum(e[2] for e in focus) if verified_coverage else None,
                known_administrative_advances=sum(e[0]==kid for e in administrative) if entries or administrative else None,
                verified_opening_byes=independent.get("opening_byes",""),
                champion_from_result_graph=(kid==champ) if champ else None,
                championship_strict_verified=(kid==champ and verified_coverage) if champ and verified_coverage else None,
                automatic_bid_independently_verified=(kid==explicit_aq) if explicit_aq else independent.get("automatic_bid",""),
                automatic_bid_source=aq_source or independent.get("bid_source",""),
                scoring_margin_per_game=sum(signed_margins)/len(signed_margins) if verified_coverage else None,
                adjusted_margin_per100=sum(adjusted)/len(adjusted) if verified_coverage and adjusted and
                                      len(adjusted)/len(focus)>=.90 else None,
                adjusted_margin_games=len(adjusted),last_strict_final_date=final_local,
                days_from_team_last_game_to_selection=(selectors[y]-final_local).days if final_local else None))
    write_csv(DEST/"conference_administrative_evidence.csv",admin_rows)
    write_csv(DEST/"conference_event_reconciliation.csv",events)
    write_csv(DEST/"conference_team_features.csv",result)
    write_csv(DEST/"conference_season_status.csv",leagues)
    write_csv(RESULTS/"kaggle_conference_coverage.csv",[dict(season=y,**{k:season_stats[y][k] for k in
        ("source_events","macfax_joined","strict_events","membership_disagreements","source_score_available")},
        tournaments=sum(bool(r["played_rows"]) for r in leagues if r["season"]==y),
        champion_graphs=sum(bool(r["champion_id"]) for r in leagues if r["season"]==y))
        for y in DEVELOPMENT])
    write_json(RESULTS/"kaggle_conference_manifest.json", dict(team_rows=len(result),conference_seasons=len(leagues),
        source=PAGE,team_event_cutoff="Shared strict MacFax eligibility mask and exact oriented game result join.",
        advancement="Wins or independently documented administrative advancements. Byes external only.",
        adjusted_margin="Average game margin per 100 plus opponent strict research AdjEM, 90% possession coverage required.",
        result_graph="Connected no duplicate eliminations; adjudicated nonplays require official sources.",
        automatic_bids="Only independently reviewed pilot labels included."))


if __name__=="__main__":
    main()
