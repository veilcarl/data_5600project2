"""Audit strict scoring coverage at named venues when independently matched."""
import pandas as pd

from paths import DEVELOPMENT, OLD, RAW, RESULTS, read_csv, write_csv
from replay import identity
from scoring_features import attach_coverage, csv, summarize
from scoring_payloads import DEST, payloads


def main():
    games=pd.read_csv(RAW/"scoring/game_scoring_coverage.csv",dtype={"game_id":str})
    source={(r["season"],r["game_id"]):identity(dict(r,date=r["game_date"]))
            for r in read_csv(OLD/"macfax/live_game_metadata.csv")}
    links, conflicts={},set()
    for season in DEVELOPMENT:
        for r in payloads(DEST/f"archive/{season}.jsonl.gz"):
            provider_venue=r.get("venue") or {}
            name=provider_venue.get("fullName")
            if not name or not provider_venue.get("id"):
                continue
            key=identity(r)
            address=provider_venue.get("address") or {}
            value=(str(provider_venue["id"]),name,address.get("city",""),address.get("state",""))
            if key in links and links[key]!=value:
                conflicts.add(key)
            links[key]=value
    physical=[]
    for r in games.itertuples():
        key=source[(str(r.season),r.game_id)]
        row = links.get(key) if key not in conflicts else None
        physical.append(dict(season=r.season,game_id=r.game_id,venue_provider=r.provider,
                             venue_provider_id=row[0] if row else "",
                             venue_name=row[1] if row else "",venue_city=row[2] if row else "",
                             venue_state=row[3] if row else "",venue_status="matched" if row else "unknown"))
    phys=pd.DataFrame(physical)
    merged=games.merge(phys,on=["season","game_id"],validate="one_to_one")
    scope=attach_coverage(merged[merged.strict_include].copy())
    by_geo=summarize(scope,["season","venue_status","venue_provider","venue_provider_id",
                           "venue_name","venue_city","venue_state"])
    csv(RAW/"scoring/game_physical_venues.csv",phys)
    csv(RAW/"scoring/coverage_by_physical_venue.csv",by_geo)
    write_csv(RESULTS/"physical_venue_coverage.csv",[
        dict(season=int(y),strict_games=len(group),venues_named=int(group.venue_status.eq("matched").sum()),
             valid_games_with_names=int((group.venue_status.eq("matched")&group.valid).sum()),
             physical_venues=int(group.loc[group.venue_status.eq("matched"),"venue_provider_id"].nunique()))
        for y,group in scope.groupby("season")])


if __name__ == "__main__":
    main()
