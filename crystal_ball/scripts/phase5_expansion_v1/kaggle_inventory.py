"""Record local official 2026 file schemas, development spans, integrity and keys."""
import csv
from collections import Counter, defaultdict

from paths import DEVELOPMENT, RESULTS, digest, write_csv, write_json
from kaggle_core import ALLOWED, DATA, DEST, EARLIEST, PAGE, RULES, source_file

KEYS={
 "Cities":("CityID",),"Conferences":("ConfAbbrev",),"MTeams":("TeamID",),
 "MTeamSpellings":("TeamNameSpelling","TeamID"),"MSeasons":("Season",),
 "MTeamConferences":("Season","TeamID"),"MTeamCoaches":("Season","TeamID","FirstDayNum","LastDayNum"),
 "MNCAATourneySlots":("Season","Slot"),"MNCAATourneySeeds":("Season","Seed"),
 "MNCAATourneySeedRoundSlots":("Seed","GameRound"),
 "MMasseyOrdinals":("Season","RankingDayNum","SystemName","TeamID"),
}
OUTCOME_KEYS=("Season","DayNum","WTeamID","LTeamID")
for name in ("MNCAATourneyCompactResults","MConferenceTourneyGames","MRegularSeasonCompactResults","MRegularSeasonDetailedResults"):
    KEYS[name]=OUTCOME_KEYS
KEYS["MGameCities"]=OUTCOME_KEYS+("CRType",)


def audited_seasons(name):
    if name=="MNCAATourneyCompactResults":
        return set(range(EARLIEST,2020))
    if name in {"MTeamCoaches","MSeasons","MTeamConferences","MNCAATourneySeeds","MNCAATourneySlots","MMasseyOrdinals"}:
        return set(range(EARLIEST,max(DEVELOPMENT)+1))
    return set(DEVELOPMENT)


def audit(path):
    table=path.stem
    fields=[]
    counts=defaultdict(Counter)
    missing=defaultdict(Counter)
    keys_seen=defaultdict(set)
    years=audited_seasons(table)
    with path.open(newline="",encoding="utf-8-sig",errors="strict") as file:
        stream=csv.reader(file)
        fields=next(stream)
        if table not in ALLOWED:
            return fields, counts, missing
        indexes=[fields.index(f) for f in KEYS[table]]
        year_ix=fields.index("Season") if "Season" in fields else None
        city_ix=fields.index("CRType") if table=="MGameCities" else None
        prev=None
        for values in stream:
            if len(values)!=len(fields):
                raise ValueError(f"{table} malformed record width")
            year=int(values[year_ix]) if year_ix is not None else 0
            if year and year not in years:
                continue
            if city_ix is not None and values[city_ix]!="Regular":
                continue
            if table=="MMasseyOrdinals" and prev is not None and year!=prev:
                keys_seen[prev].clear()
            if table=="MMasseyOrdinals" and prev is not None and year<prev:
                raise ValueError("Massey inventory requires chronological seasons")
            prev=year
            key=tuple(values[i] for i in indexes)
            counts[year]["rows"]+=1
            counts[year]["duplicate_key_rows"]+=key in keys_seen[year]
            counts[year]["missing_key_rows"]+=not all(key)
            keys_seen[year].add(key)
            for i,value in enumerate(values):
                if not value.strip():
                    missing[year][fields[i]]+=1
    return fields, counts, missing


def main():
    inventory, detail, gaps = [],[],[]
    for file in sorted(DATA.glob("*.csv")):
        fields,counts,missing=audit(file)
        for year,metrics in sorted(counts.items()):
            detail.append(dict(file=file.name,season=year or "",rows=metrics["rows"],
                               duplicate_key_rows=metrics["duplicate_key_rows"],missing_key_rows=metrics["missing_key_rows"],
                               missing_cells=sum(missing[year].values())))
            for col,n in sorted(missing[year].items()):
                gaps.append(dict(file=file.name,season=year or "",column=col,missing_cells=n))
        positives=[y for y in counts if y]
        inventory.append(dict(file=file.name,bytes=file.stat().st_size,sha256=digest(file),
            columns="|".join(fields),audit_key="|".join(KEYS.get(file.stem,())),
            audit_scope="scoped_rows_only" if counts else "header_and_sha256_only",
            rows_audited=sum(c["rows"] for c in counts.values()) if counts else None,
            earliest_audited_season=min(positives,default=None),latest_audited_season=max(positives,default=None)))
    assert set(ALLOWED)<=set(p.stem for p in DATA.glob("*.csv"))
    write_csv(DEST/"dataset_file_inventory.csv",inventory)
    write_csv(DEST/"dataset_season_inventory.csv",detail)
    write_csv(DEST/"dataset_missing_values.csv",gaps,["file","season","column","missing_cells"])
    write_json(RESULTS/"kaggle_dataset_manifest.json",dict(edition="march-machine-learning-mania-2026",
        input_location="data/raw/phase5/kaggle/2026",files=len(inventory),source_bytes=sum(r["bytes"] for r in inventory),
        files_with_scoped_row_audit=sum(r["audit_scope"]=="scoped_rows_only" for r in inventory),
        user_supplied=True,no_network_download_by_agent=True,
        rule_page=RULES,data_page=PAGE,rights="The rules list CC BY 4.0 and academic use and restrict competition data sharing. Private/local under the accepted rules.",
        reserved_outcomes_semantically_read=False,prior_tournament_outcome_last_season=2019))


if __name__=="__main__":
    main()
