"""Build Selection Sunday coach features with prior-only results and dated assignments."""
from collections import defaultdict, Counter
from datetime import date

from paths import DEVELOPMENT, RAW, REFERENCE, RESULTS, paragraphs, read_csv, write_csv, write_json
from kaggle_brackets import stage
from kaggle_core import DEST, EARLIEST, PAGE, crosswalk, day0, metadata, source_rows
from common import normalized

CAREER_YEARS=range(EARLIEST, max(DEVELOPMENT)+1)
# The latest feature cutoff is 2021. The last prior played NCAA tournament is 2019.
PRIOR_YEARS=range(EARLIEST,2020)
MEDALS=("appearances","wins","sweet_sixteen","elite_eight","final_fours","titles")


def assigned(appointments, year, team, day):
    return [r for r in appointments[year,team] if r[0]<=day<=r[1]]


def historic_rounds(seed, feeds, matches):
    entrants={k:v for k,v in seed.items()}
    match_by_pair=defaultdict(list)
    for game in matches:
        match_by_pair[frozenset((game["WTeamID"],game["LTeamID"]))].append(game)
    results=[]
    for slot in sorted(feeds,key=lambda k:(stage(k),k)):
        a,b=feeds[slot]
        if a not in entrants or b not in entrants:
            continue
        hit=match_by_pair.pop(frozenset((entrants[a],entrants[b])),[])
        if len(hit)==1:
            game=hit[0]
            entrants[slot]=game["WTeamID"]
            results.append((stage(slot),game))
    return results


def history(appointments):
    seed, slots, results=defaultdict(dict),defaultdict(dict),defaultdict(list)
    for r in source_rows("MNCAATourneySeeds",PRIOR_YEARS):
        seed[int(r["Season"])][r["Seed"]]=r["TeamID"]
    for r in source_rows("MNCAATourneySlots",PRIOR_YEARS):
        slots[int(r["Season"])][r["Slot"]]=(r["StrongSeed"],r["WeakSeed"])
    for r in source_rows("MNCAATourneyCompactResults",PRIOR_YEARS):
        results[int(r["Season"])].append(r)
    measures=defaultdict(Counter)
    status=[]
    for y in PRIOR_YEARS:
        mapped=historic_rounds(seed[y],slots[y],results[y])
        unassigned=0
        seen=set()
        for event_stage,game in sorted(mapped,key=lambda x:(int(x[1]["DayNum"]),x[0])):
            for side in ("W","L"):
                team=game[side+"TeamID"]
                inds=assigned(appointments,y,team,int(game["DayNum"]))
                if len(inds)!=1:
                    unassigned+=1
                    continue
                coach=inds[0][2]
                if (coach,team) not in seen:
                    measures[y,coach]["appearances"]+=1
                    seen.add((coach,team))
                if event_stage in (3,4,5):
                    measures[y,coach][{3:"sweet_sixteen",4:"elite_eight",5:"final_fours"}[event_stage]]+=1
                if side=="W":
                    measures[y,coach]["wins"]+=1
                    if event_stage==6:
                        measures[y,coach]["titles"]+=1
        status.append(dict(season=y,tourney_results=len(results[y]),games_round_matched=len(mapped),
                    games_unresolved=len(results[y])-len(mapped),unassigned_coach_game_sides=unassigned))
    return measures,status


def main():
    appointments=defaultdict(list)
    roles=defaultdict(set)
    for row in source_rows("MTeamCoaches",CAREER_YEARS):
        y,k,c=int(row["Season"]),row["TeamID"],row["CoachName"]
        a,b=int(row["FirstDayNum"]),int(row["LastDayNum"])
        if a>b:
            raise ValueError(f"Reversed coaching interval: {y}/{k}")
        appointments[y,k].append((a,b,c))
        roles[c].add((y,k))
    cutoff={int(r["season"]):date.fromisoformat(r["selection_date"]) for r in read_csv(RAW/"cutoff/eligibility.csv")}
    prior,results_coverage=history(appointments)
    supplementary=paragraphs(REFERENCE/"kaggle_coaching_history.json")
    manual={(int(r["season"]),r["team_id"]):r for r in read_csv(RAW/"pilots/coach_selection_features.csv")}
    xwalk=crosswalk()
    fields={(int(r["season"]),r["team_id"]) for r in read_csv(DEST/"bracket_teams.csv")}
    meta=metadata()
    coverage=defaultdict(Counter)
    out, audits=[],[]
    for (y,k),tid in sorted(xwalk.items()):
        day=(cutoff[y]-day0(meta[y])).days
        candidates=assigned(appointments,y,k,day)
        selected=candidates[0] if len(candidates)==1 else None
        anchor=manual.get((y,tid))
        c=coverage[y]
        c["team_seasons"]+=1
        c["tournament_entrants"]+=(y,tid) in fields
        if not selected:
            c["unresolved"]+=1
            c["entrant_unresolved"]+=(y,tid) in fields
        coach=selected[2] if selected else ""
        years={s for s,team in roles[coach] if s<y}
        ten=1 if coach else None
        if coach:
            while (y-ten,k) in roles[coach]:
                ten+=1
        supp=supplementary.get(coach)
        prior_censored=EARLIEST in years
        program_censored=bool(ten is not None and y-ten+1==EARLIEST)
        pre_1985_add=EARLIEST-supp["first_season"] if supp else 0
        if program_censored and supp and k==supp["current_pre1985_team"]:
            ten+=EARLIEST-supp["current_first_season"]
            program_censored=False
        scores=Counter()
        if coach:
            for prev in range(EARLIEST,y):
                scores.update(prior[prev,coach])
        verified_interim=(anchor["interim"] if anchor and
                         normalized(anchor["head_coach"])==normalized(coach) else "")
        one=dict(season=y,team_id=tid,coach_id=coach,daynum_forecast=day,
            assignment_status="matched" if coach else "overlapping_intervals" if candidates else "no_interval",
            interval_first_day=selected[0] if selected else None,interval_verified_through_forecast=day if selected else None,
            program_tenure_seasons=ten,program_tenure_left_censored=program_censored if coach else None,
            first_year_at_current_program=(not any(s<y and team==k for s,team in roles[coach])) if coach else None,
            first_year_of_current_stint=(ten==1) if coach else None,
            career_first_year_observed=(not years and not supp) if coach else None,
            career_first_year_confirmed=False if coach and (years or supp) else None,
            prior_d1_head_coach_seasons_observed=(len(years)+pre_1985_add) if coach else None,
            prior_d1_pre1985_seasons_added=pre_1985_add if coach else None,
            known_head_coaching_history_crosses_1985=prior_censored if coach else None,
            head_coaching_history_status=("verified_pre1985_career" if supp else
                      "left_censored_active_at_1985_boundary" if prior_censored else
                      "dataset_window_no_independent_birth_of_career" if coach else "assignment_unresolved"),
            prior_ncaa_history_bounded_to_1985=(prior_censored or bool(supp)) if coach else None,
            interim_independent=verified_interim or None,
            independent_interim_source=anchor["source"] if verified_interim else "",
            pre1985_career_source=supp["source"] if supp else "",data_source=PAGE,
            **{f"prior_ncaa_{name}_since_1985":scores[name] if coach else None for name in MEDALS})
        out.append(one)
        c["matched"]+=bool(coach)
        c["interim_or_permanent_verified"]+=bool(verified_interim)
        c["left_censored_observed"]+=prior_censored
        c["pre1985_augmented"]+=bool(supp)
        if anchor:
            pilots=anchor["prior_ncaa_appearances"]
            audits.append(dict(season=y,team_id=tid,independent_coach=anchor["head_coach"],
                     matched=normalized(anchor["head_coach"])==normalized(coach),
                     independent_prior_appearances=pilots,kaggle_prior_appearances=one["prior_ncaa_appearances_since_1985"],
                     appearances_equal=(int(pilots)==scores["appearances"]) if pilots else None,source=anchor["source"]))
    write_csv(DEST/"coach_features.csv",out)
    write_csv(DEST/"coach_independent_pilot_comparison.csv",audits)
    write_csv(RESULTS/"kaggle_coach_coverage.csv",[dict(season=y,**{k:coverage[y][k] for k in (
        "team_seasons","matched","unresolved","tournament_entrants","entrant_unresolved",
        "interim_or_permanent_verified","left_censored_observed","pre1985_augmented")}) for y in DEVELOPMENT])
    write_csv(RESULTS/"kaggle_coach_prior_round_reconciliation.csv",results_coverage)
    write_json(RESULTS/"kaggle_coach_manifest.json",dict(rows=len(out),prior_history_start=1985,
        prior_results_last_season=2019,scope="Season y uses accomplishments from tournament editions strictly before y.",
        dates="inclusive published assignment DayNum intervals, no same-day intraday inference",
        counts="Played NCAA games including opening round; stage appearances credited to active coach at event.",
        caveats="Pre-1985 tournament accomplishments absent. On-court historical results intentionally unadjusted for vacatur.",
        source=PAGE))


if __name__=="__main__":
    main()
