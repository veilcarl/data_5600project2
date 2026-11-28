"""Inventory every ranking system and label date without using held-out rankings."""
import csv
from collections import Counter, defaultdict

from paths import RESULTS, write_csv, write_json
from kaggle_core import DEST, source_file


def main():
    slots=defaultdict(set)
    counts=Counter()
    with source_file("MMasseyOrdinals").open(newline="",encoding="utf-8-sig") as file:
        source=csv.reader(file)
        assert next(source)[0:3]==["Season","RankingDayNum","SystemName"]
        for season,day,system,*unused in source:
            key=int(season),system
            slots[key].add(int(day))
            counts[key]+=1
    write_csv(DEST/"massey/system_all_edition_presence.csv",
        [dict(season=y,system=sys,metadata_rows=counts[y,sys],days=len(dates),
              first_labeled_day=min(dates),last_labeled_day=max(dates))
         for (y,sys),dates in sorted(slots.items())])
    write_json(RESULTS/"kaggle_massey_catalog_manifest.json",dict(
        first_source_season=min(y for y,sys in slots),last_source_season=max(y for y,sys in slots),
        distinct_system_codes=len({sys for y,sys in slots}),season_system_pairs=len(slots),
        rows=sum(counts.values()),post2021_or_2020_rank_values_processed=False,
        selection_weight=0,scope="Header plus season, system code and labeled day only. No later ranks or outcomes applied."))


if __name__=="__main__":
    main()
