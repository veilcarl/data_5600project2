"""Quantify crosswalk schedule support, conference mappings and geographic feasibility."""
from collections import defaultdict, Counter

from paths import DEVELOPMENT, RAW, RESULTS, is_true, read_csv, write_csv, write_json
from cutoff import CITY_ZONES, ZONES
from kaggle_core import DEST


def main():
    teamrows=list(read_csv(DEST/"team_crosswalk.csv"))
    memberships=Counter((r["season"],r["kaggle_conference"],r["macfax_conference"]) for r in teamrows if r["status"]=="matched")
    member_counts=Counter()
    for (year,kc,mc),count in memberships.items():
        member_counts[year,kc]+=count
    write_csv(DEST/"conference_crosswalk_validation.csv",[dict(season=y,kaggle_conference=kc,macfax_conference=mc,
        teams=n,share_of_kaggle_conference=n/member_counts[y,kc])
        for (y,kc,mc),n in sorted(memberships.items())])
    eligibility={r["game_id"]:r for r in read_csv(RAW/"cutoff/eligibility.csv")}
    support=defaultdict(Counter)
    geos=defaultdict(set)
    national=defaultdict(Counter)
    for row in read_csv(DEST/"macfax_game_reconciliation.csv"):
        y=int(row["season"])
        item=eligibility[row["game_id"]]
        strict=is_true(row["strict_include"])
        exact=bool(row["compact_daynum"])
        city=row["city_id"]
        if strict:
            national[y]["strict_games"]+=1
            national[y]["games_with_city"]+=bool(city)
            national[y]["guaranteed_timezone_from_city_review"]+=bool(city and (row["city"] in CITY_ZONES or row["state"] in ZONES))
            national[y]["site_conflicts"]+=bool(exact and not is_true(row["site_agrees"]))
        for side,t in (("home",item["home_team_id"]),("away",item["away_team_id"])):
            key=y,t
            c=support[key]
            c["all_games"]+=1
            c["composite_reconciled"]+=exact
            c["strict_games"]+=strict
            c["strict_geocoded_city"]+=bool(strict and city)
            c["strict_site_agrees"]+=bool(strict and is_true(row["site_agrees"]))
            if strict and city:
                geos[key].add(city)
    evidence=[]
    for r in teamrows:
        key=int(r["season"]),r["macfax_team_id"]
        c=support[key]
        evidence.append(dict(season=key[0],team_id=key[1],kaggle_team_id=r["kaggle_team_id"],name_status=r["status"],
            reconciled_games=c["composite_reconciled"],all_legacy_games=c["all_games"],
            game_identity_match_fraction=c["composite_reconciled"]/c["all_games"] if c["all_games"] else None,
            strict_geocoded_city_games=c["strict_geocoded_city"],strict_games=c["strict_games"],
            strict_distinct_known_cities=len(geos[key]),strict_site_agrees=c["strict_site_agrees"]))
    write_csv(DEST/"team_crosswalk_schedule_validation.csv",evidence)
    write_csv(RESULTS/"kaggle_geography_feasibility.csv",[dict(season=y,**national[y]) for y in DEVELOPMENT])
    write_json(RESULTS/"kaggle_geography_manifest.json",dict(
        candidate_only=True,city_scope="Kaggle CityID records mapped with the strict game mask and confirmed identity.",
        potential="City-level straight-line average distance and time-zone difference require historically resolved arena and team origins.",
        unavailable="Coordinates, arena elevations, day-to-day itineraries and completion timestamps are not supplied.",
        bracket_sites="Use independently announced sites or set-valued candidate sites with known provenance only.",
        external_geo_requests=0))


if __name__=="__main__":
    main()
