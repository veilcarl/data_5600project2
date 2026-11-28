"""Reconcile Kaggle regular-season game, location and box inputs with MacFax."""
from collections import Counter, defaultdict
from datetime import date, timedelta
import gzip
from zoneinfo import ZoneInfo

from paths import DEVELOPMENT, GAMES, OLD, RAW, ROOT, RESULTS, is_true, read_csv, write_csv, write_json
from cutoff import CITY_ZONES, ZONES, parse
from kaggle_core import DEST, PAGE, crosswalk, metadata, on_day, source_rows
from team_boxes import DEST as TEAM_BOXES

BOX={"FGM":"fgm","FGA":"fga","FGM3":"fg3m","FGA3":"fg3a","FTM":"ftm","FTA":"fta","OR":"oreb",
     "DR":"dreb","Ast":"ast","TO":"tov","Stl":"stl","Blk":"blk","PF":"pf"}


def game_key(row):
    return tuple(row[field] for field in ("Season","DayNum","WTeamID","LTeamID"))


def scored_key(day,winner,loser,wscore,lscore):
    return str(day),str(winner),str(loser),str(wscore),str(lscore)


def box_valid(row, side):
    d={field:int(row[side+field]) for field in BOX}
    return (d["FGA"]>0 and min(d.values())>=0 and d["FGM3"]<=min(d["FGM"],d["FGA3"])
        and d["FGA3"]<=d["FGA"] and d["FGM"]-d["FGM3"]<=d["FGA"]-d["FGA3"]
        and d["FTM"]<=d["FTA"] and 2*d["FGM"]+d["FGM3"]+d["FTM"]==int(row[side+"Score"]))


def read_mac_boxes():
    import csv
    for y in DEVELOPMENT:
        with gzip.open(TEAM_BOXES/f"{y}.csv.gz","rt",newline="") as handle:
            for row in csv.DictReader(handle):
                yield row


def one_per_key(rows,key):
    grouped=defaultdict(list)
    for row in rows:
        grouped[key(row)].append(row)
    return grouped


def main():
    mapped=crosswalk()
    season_meta=metadata()
    city={r["CityID"]:r for r in source_rows("Cities")}
    loc=one_per_key((r for r in source_rows("MGameCities") if r["CRType"]=="Regular"),game_key)
    compact=one_per_key(source_rows("MRegularSeasonCompactResults"),game_key)
    detailed=one_per_key(source_rows("MRegularSeasonDetailedResults"),game_key)
    cut={r["game_id"]:r for r in read_csv(RAW/"cutoff/eligibility.csv")}
    physical={r["game_id"]:r for r in read_csv(RAW/"scoring/game_physical_venues.csv")}
    starts=defaultdict(set)
    for r in read_csv(ROOT/"data/raw/team_games_rows.csv"):
        if r["start_utc"]:
            starts[r["game_id"]].add(r["start_utc"])
    mac_stats={(r["game_id"],r["team_id"]):r for r in read_mac_boxes()}
    facts,mac_locations, box_fill, events, mapped_coaches = [],[],[],[],[]
    facts_index=defaultdict(list)
    known_site={}
    differences=defaultdict(Counter)
    for key, group in compact.items():
        season,day,w,l=key
        y=int(season)
        identities=tuple(mapped.get((y,t),"") for t in (w,l))
        if len(group)!=1 or not all(identities):
            differences[y]["kaggle_unlinked_or_duplicate"]+=len(group)
            continue
        entry=group[0]
        when=on_day(season_meta[y],day)
        dates=scored_key(when,*identities,entry["WScore"],entry["LScore"])
        facts_index[(y,dates)].append(key)
        detail=detailed.get(key,[])
        usable=len(detail)==1 and all(detail[0][f]==entry[f] for f in entry) and all(box_valid(detail[0],t) for t in ("W","L"))
        place=loc.get(key,[])
        gid=place[0]["CityID"] if len(place)==1 and place[0]["CityID"] in city else ""
        facts.append(dict(season=y,day_num=day,winner_kaggle=w,loser_kaggle=l,winner_id=identities[0],
            loser_id=identities[1],game_local_date=str(when),winner_score=entry["WScore"],loser_score=entry["LScore"],
            winner_site=entry["WLoc"],overtimes=entry["NumOT"],city_id=gid,
            city=city[gid]["City"] if gid else "",state=city[gid]["State"] if gid else "",arithmetic_box_valid=usable))
        known_site[key]=(gid,usable)
    used=Counter()
    matched_raw={}
    for row in read_csv(GAMES):
        if not is_true(row["is_home"]):
            continue
        y,gid=int(row["season"]),row["game_id"]
        c=differences[y]
        c["macfax_games"]+=1
        if cut[gid]["strict_include"]=="True":
            c["strict_games"]+=1
        when=date.fromisoformat(row["game_date"])
        home_won=int(row["pts"])>int(row["opp_pts"])
        ranked=(row["team_id"],row["opp_id"],row["pts"],row["opp_pts"])
        if not home_won:
            ranked=(ranked[1],ranked[0],ranked[3],ranked[2])
        calls=facts_index.get((y,scored_key(when,*ranked)),[])
        key=calls[0] if len(calls)==1 else None
        status="exact_stored_date_score_identity" if key else "duplicate_or_unmatched"
        if not calls:
            candidates=[k for delta in (-1,1) for k in facts_index.get((y,scored_key(when+timedelta(days=delta),*ranked)),[])]
            if len(candidates)==1:
                alt=candidates[0]
                source_venue=physical[gid]
                place=city.get(known_site[alt][0],{})
                city_name=source_venue["venue_city"] or place.get("City","")
                state=source_venue["venue_state"] or place.get("State","")
                zone=CITY_ZONES.get(city_name,ZONES.get(state,""))
                unique_start=starts[gid]
                if zone and len(unique_start)==1:
                    local=parse(next(iter(unique_start))).astimezone(ZoneInfo(zone)).date()
                    if local==on_day(season_meta[y],alt[1]):
                        key,status=alt,"confirmed_venue_local_rollover"
                if key is None:
                    status="adjacent_score_match_local_date_unverified"
        if key:
            used[key]+=1
        matched_raw[gid]=(y,row,key,status,home_won)
    for gid,(y,row,key,status,home_won) in matched_raw.items():
        c=differences[y]
        if key and used[key]!=1:
            key,status=None,"one_to_many_composite_match"
        if not key:
            c[status]+=1
            mac_locations.append(dict(season=y,game_id=gid,match_status=status,game_local_date="",city_id="",city="",state="",
                  kaggle_winner_site="",macfax_winner_site="",site_agrees="",kaggle_ot="",macfax_ot="",overtime_agrees="",
                  strict_include=cut[gid]["strict_include"],compact_daynum="",winner_kaggle="",loser_kaggle="",
                  box_candidates=0,box_checked_cells=0,box_disagree_cells=0))
            continue
        c["matched"]+=1
        c[status]+=1
        if cut[gid]["strict_include"]=="True":
            c["strict_matched"]+=1
        record=compact[key][0]
        cityid,detail_ok=known_site[key]
        ks=record["WLoc"]
        ms="N" if is_true(row["neutral_site"]) else "H" if home_won else "A"
        ko=int(record["NumOT"])
        mo=max(0,int(row["period_count"])-2) if row["period_count"] else None
        c["site_differences"]+=ks!=ms
        c["ot_differences"]+=mo is not None and mo!=ko
        c["venues_available"]+=bool(cityid)
        names=city.get(cityid,{})
        fill=checks=disagree=0
        if detail_ok:
            kbox=detailed[key][0]
            ids=(row["team_id"],row["opp_id"]) if home_won else (row["opp_id"],row["team_id"])
            for side,tid in zip(("W","L"),ids,strict=True):
                mbox=mac_stats.get((gid,tid),{})
                values={mf:int(kbox[side+kg]) for kg,mf in BOX.items()}
                if not mbox or not int(mbox["fga"]):
                    fill+=1
                    box_fill.append(dict(season=y,game_id=gid,team_id=tid,status="unapplied_candidate",
                      strict_include=cut[gid]["strict_include"],**values))
                else:
                    checks+=len(values)
                    disagree+=sum(int(mbox[col])!=value for col,value in values.items())
        else:
            c["detailed_box_unusable_or_missing"]+=1
        c["box_fill_candidate_sides"]+=fill
        c["box_checked_cells"]+=checks
        c["box_disagreements"]+=disagree
        mac_locations.append(dict(season=y,game_id=gid,match_status=status,game_local_date=str(on_day(season_meta[y],key[1])),
            city_id=cityid,city=names.get("City",""),state=names.get("State",""),kaggle_winner_site=ks,macfax_winner_site=ms,
            site_agrees=ks==ms,kaggle_ot=ko,macfax_ot=mo,overtime_agrees=(ko==mo) if mo is not None else None,
            strict_include=cut[gid]["strict_include"],compact_daynum=key[1],winner_kaggle=key[2],loser_kaggle=key[3],
            box_candidates=fill,box_checked_cells=checks,box_disagree_cells=disagree))
    assert len(mac_locations)==len(cut)
    fields=sorted(set().union(*(x.keys() for x in differences.values())))
    write_csv(DEST/"regular_game_facts.csv",facts)
    write_csv(DEST/"macfax_game_reconciliation.csv",mac_locations)
    write_csv(DEST/"team_box_fill_candidates.csv",box_fill)
    write_csv(RESULTS/"kaggle_game_coverage.csv",[dict(season=y,**{k:differences[y][k] for k in fields}) for y in DEVELOPMENT])
    write_json(RESULTS/"kaggle_game_manifest.json",dict(macfax_games=len(mac_locations),mapped_kaggle_games=len(facts),
        kaggle_city_start=2010,score_key="Season, mapped teams, oriented final score and exact date or verified venue-local rollover",
        completion="Kaggle DayNum and viewed schedule times do not establish final availability.",
        data_source=PAGE,applied_box_or_venue_replacements=False))


if __name__=="__main__":
    main()
