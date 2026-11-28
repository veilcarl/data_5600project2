"""Build the private season-aware Kaggle/MacFax team crosswalk."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from paths import DEVELOPMENT, OLD, RAW, REFERENCE, RESULTS, V3, digest, paragraphs, read_csv, write_csv, write_json
from common import normalized

DATA=OLD/"kaggle/2026"
DEST=RAW/"kaggle/2026"
RULES="https://www.kaggle.com/competitions/march-machine-learning-mania-2026/rules"
PAGE="https://www.kaggle.com/competitions/march-machine-learning-mania-2026/data"
ALLOWED={
 "MTeams","MTeamSpellings","MSeasons","MTeamConferences","Conferences",
 "MNCAATourneySeeds","MNCAATourneySlots","MNCAATourneySeedRoundSlots","MTeamCoaches",
 "MNCAATourneyCompactResults","MConferenceTourneyGames","MGameCities","Cities",
 "MRegularSeasonCompactResults","MRegularSeasonDetailedResults","MMasseyOrdinals"
}
EARLIEST=1985


def source_file(table):
    if table not in ALLOWED:
        raise ValueError(f"Table is outside Phase 5 development scope: {table}")
    return DATA/f"{table}.csv"


def source_rows(table, seasons=DEVELOPMENT):
    allow=set(seasons)
    for row in read_csv(source_file(table)):
        if "Season" not in row or int(row["Season"]) in allow:
            yield row


def metadata():
    return {int(row["Season"]):row for row in source_rows("MSeasons",range(EARLIEST,max(DEVELOPMENT)+1))}


def day0(season_meta):
    return datetime.strptime(season_meta["DayZero"],"%m/%d/%Y").date()


def on_day(season_meta, n):
    return day0(season_meta)+timedelta(days=int(n))


def v3_rows():
    fields=("season","team_id","team","team_slug","conference","made_tournament","first_four","tournament_seed")
    for row in read_csv(V3):
        if int(row["season"]) in DEVELOPMENT:
            yield {key: row[key] for key in fields}


def export_crosswalk():
    teams={r["TeamID"]:r for r in source_rows("MTeams")}
    seasons=defaultdict(dict)
    for r in source_rows("MTeamConferences"):
        seasons[int(r["Season"])][r["TeamID"]]=r["ConfAbbrev"]
    names, official = defaultdict(set), defaultdict(set)
    for kid,t in teams.items():
        official[normalized(t["TeamName"])].add(kid)
    for row in source_rows("MTeamSpellings"):
        names[normalized(row["TeamNameSpelling"])].add(row["TeamID"])
    ref=REFERENCE/"kaggle_team_alias_review.json"
    reviewed=paragraphs(ref) if ref.exists() else {}
    rows, summary = [], defaultdict(Counter)
    for mac in v3_rows():
        year=int(mac["season"])
        key_variants={normalized(mac["team"]),normalized(mac["team_slug"])}
        active={kid for kid in seasons[year] if int(teams[kid]["FirstD1Season"])<=year<=int(teams[kid]["LastD1Season"])}
        verified=reviewed.get(mac["team_id"])
        restricted={verified["kaggle_team_id"]} & active if verified else set()
        primary=set().union(*(official[k] for k in key_variants)) & active
        variants=set().union(*(names[k] for k in key_variants)) & active
        candidates=restricted or primary or variants
        # A spelling colliding with a different canonical name requires review.
        if not restricted and primary and variants - primary:
            candidates |= variants
        method="reviewed historical alias" if restricted else "exact canonical name" if primary else "exact listed spelling"
        state="matched" if len(candidates)==1 else "ambiguous" if candidates else "unmatched"
        kid=next(iter(candidates)) if state=="matched" else ""
        rows.append(dict(season=year,macfax_team_id=mac["team_id"],macfax_team=mac["team"],
            kaggle_team_id=kid,kaggle_team=teams[kid]["TeamName"] if kid else "",status=state,
            method=method if kid else "",macfax_conference=mac["conference"],
            kaggle_conference=seasons[year].get(kid,""),candidate_kaggle_ids="|".join(sorted(candidates))))
    duplicate=Counter((r["season"],r["kaggle_team_id"]) for r in rows if r["kaggle_team_id"])
    for row in rows:
        key=(row["season"],row["kaggle_team_id"])
        if duplicate[key]>1:
            row.update(status="duplicate_identity",kaggle_team_id="",kaggle_team="",method="")
        summary[row["season"]][row["status"]]+=1
    unmatched_kaggle = []
    linked={(r["season"],r["kaggle_team_id"]) for r in rows if r["kaggle_team_id"]}
    for y in DEVELOPMENT:
        for kid in sorted(seasons[y]):
            if (y,kid) not in linked:
                unmatched_kaggle.append(dict(season=y,kaggle_team_id=kid,kaggle_team=teams[kid]["TeamName"],
                    status="kaggle_only_or_macfax_alias_unresolved"))
    write_csv(DEST/"team_crosswalk.csv", rows)
    write_csv(DEST/"unlinked_kaggle_d1_memberships.csv",unmatched_kaggle,
              ["season","kaggle_team_id","kaggle_team","status"])
    stats=[dict(season=y,macfax_teams=sum(summary[y].values()),kaggle_conference_team_count=len(seasons[y]),
                **{k:summary[y][k] for k in ("matched","unmatched","ambiguous","duplicate_identity")}) for y in DEVELOPMENT]
    write_csv(RESULTS/"kaggle_crosswalk_coverage.csv",stats)
    return rows


def crosswalk():
    return {(int(row["season"]),row["kaggle_team_id"]):row["macfax_team_id"]
            for row in read_csv(DEST/"team_crosswalk.csv") if row["status"]=="matched"}


def main():
    export_crosswalk()


if __name__=="__main__":
    main()
