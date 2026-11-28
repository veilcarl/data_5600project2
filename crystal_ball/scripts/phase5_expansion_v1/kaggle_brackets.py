"""Reconstruct tournament slot topology from seeds and slots without results."""
from collections import Counter, defaultdict
from functools import lru_cache
import re

from paths import DEVELOPMENT, RAW, RESULTS, is_true, read_csv, write_csv, write_json
from kaggle_core import DEST, PAGE, crosswalk, metadata, source_rows, v3_rows
from common import normalized


def stage(slot):
    if re.fullmatch(r"[WXYZ]\d{2}",slot):
        return 0
    if re.fullmatch(r"R[1-6].+",slot):
        return int(slot[1])
    raise ValueError(f"Unexpected slot: {slot}")


def region_name(value):
    return "Washington, DC" if normalized(value) == "washingtondc" else value


def validate_graph(leaves, feeds, root):
    used=Counter(n for inputs in feeds.values() for n in inputs)
    if set(used)!=(set(leaves)|set(feeds))-{root} or set(used.values())!={1}:
        raise ValueError("Dangling, duplicate, or missing bracket edge")
    if set(leaves)&set(feeds) or root not in feeds:
        raise ValueError("Bracket leaf and slot keys overlap or final is missing")

    @lru_cache(None)
    def entrants(node):
        return (leaves[node],) if node in leaves else tuple(sorted(
            item for edge in feeds[node] for item in entrants(edge)))

    if sorted(entrants(root))!=sorted(leaves.values()) or len(set(leaves.values()))!=len(leaves):
        raise ValueError("Bracket final does not reach every entrant exactly once")
    return {slot:entrants(slot) for slot in feeds}, used


def independent_graph(y, rows):
    grouped={r["slot_id"]:(r["input_a"],r["input_b"]) for r in rows if int(r["season"])==y}
    leaf={e:e.split(":")[1] for p in grouped.values() for e in p if e.startswith("team:")}
    trees,_ = validate_graph(leaf,grouped,"championship")
    return {tuple(leafs):slot for slot,leafs in trees.items()}


def main():
    xwalk=crosswalk()
    rounds={(r["Seed"],int(r["GameRound"])):(r["GameSlot"],r["EarlyDayNum"],r["LateDayNum"])
            for r in source_rows("MNCAATourneySeedRoundSlots")}
    seasons=metadata()
    seed_source,slot_source=defaultdict(list),defaultdict(list)
    for r in source_rows("MNCAATourneySeeds"):seed_source[int(r["Season"])].append(r)
    for r in source_rows("MNCAATourneySlots"):slot_source[int(r["Season"])].append(r)
    original=list(read_csv(RAW/"brackets/announced_nodes.csv"))
    original_teams={(int(r["season"]),r["team_id"]):r for r in read_csv(RAW/"brackets/announced_teams.csv")}
    sites={(int(r["season"]),r["slot_id"]):r for r in read_csv(RAW/"brackets/announced_sites.csv")}
    legacy=defaultdict(dict)
    for r in v3_rows():
        if is_true(r["made_tournament"]):
            legacy[int(r["season"])][r["team_id"]]=(int(float(r["tournament_seed"])),bool(is_true(r["first_four"])))
    teams_out, slots_out, paths, audits = [],[],[],[]
    fingerprints=[]
    for y in DEVELOPMENT:
        year=seasons[y]
        name={c:region_name(year["Region"+c]) for c in "WXYZ"}
        seeds={r["Seed"]:xwalk[y,r["TeamID"]] for r in seed_source[y]}
        feeds={r["Slot"]:(r["StrongSeed"],r["WeakSeed"]) for r in slot_source[y]}
        assert len(seeds)==len(seed_source[y]) and len(feeds)==len(slot_source[y])
        leaves, _=validate_graph(seeds,feeds,"R6CH")
        assert len(feeds)==len(seeds)-1
        assert Counter(map(stage,feeds))=={0:1 if y<=2010 else 4,1:32,2:16,3:8,4:4,5:2,6:1}
        assert {team:(int(seed[1:3]),len(seed)>3) for seed,team in seeds.items()}==legacy[y]
        parents={key:target for target,pair in feeds.items() for key in pair}
        independent=independent_graph(y,original) if any(int(r["season"])==y for r in original) else {}
        if independent:
            assert set(independent)==set(leaves.values()), f"Announced topology mismatch {y}"
        status="independent_announced_parity" if independent else "retrospective_kaggle_topology"
        region_errors=0
        for seed,tid in seeds.items():
            verified=original_teams.get((y,tid))
            if verified and normalized(verified["region"])!=normalized(name[seed[0]]):
                region_errors+=1
            teams_out.append(dict(season=y,team_id=tid,kaggle_seed=seed,seed=int(seed[1:3]),region=name[seed[0]],
                play_in_slot=seed[:3] if len(seed)>3 else "",first_main_slot=parents[seed[:3] if len(seed)>3 else seed],field_status=status))
            current=seed
            while current in parents:
                current=parents[current]
                r=stage(current)
                catalog=rounds.get((seed,r))
                matches=bool(catalog and catalog[0]==current)
                paths.append(dict(season=y,team_id=tid,seed=seed,potential_slot=current,game_round=r,
                    reference_slot=catalog[0] if catalog else "",reference_slot_matches=matches,
                    reference_daynum_low=catalog[1] if matches else "",
                    reference_daynum_high=catalog[2] if matches else "",
                    timing_status="generic_reference_only"))
        assert not region_errors, f"Region disagreement {y}"
        for slot,(a,b) in feeds.items():
            r=stage(slot)
            region_codes=([slot[0]] if r==0 else [slot[2]] if r in (1,2,3,4) else list(slot[2:]) if r==5 else [])
            others=sites.get((y,independent.get(leaves[slot],"")),{})
            planned=others.get("scheduled_site","")
            candidate=others.get("candidate_sites","")
            slots_out.append(dict(season=y,slot=slot,game_round=r,
                historical_round_label=("Opening Round" if y<=2010 else "First Four") if r==0 else
                   "Second Round" if r==1 and 2011<=y<=2015 else "Third Round" if r==2 and 2011<=y<=2015 else
                   ["","First Round","Second Round","Regional Semifinal","Regional Final","National Semifinal","Championship"][r],
                regions="|".join(name[c] for c in region_codes),input_a_type="team" if a in seeds else "feeder_slot",
                input_a=seeds.get(a,a),input_b_type="team" if b in seeds else "feeder_slot",input_b=seeds.get(b,b),
                winner_to=parents.get(slot,""),potential_entrants=len(leaves[slot]),
                scheduled_site=planned,site_options=candidate,site_source=others.get("source",""),field_status=status))
        yearpaths=[r for r in paths if r["season"]==y]
        audit=dict(season=y,teams=len(seeds),slots=len(feeds),status=status,independent_nodes=len(independent),
                   seed_region_mismatches=region_errors,seed_round_reference_matches=sum(p["reference_slot_matches"] for p in yearpaths),
                   seed_round_reference_tests=len(yearpaths))
        audits.append(audit)
    write_csv(DEST/"bracket_teams.csv",teams_out)
    write_csv(DEST/"bracket_slots.csv",slots_out)
    write_csv(DEST/"bracket_seed_paths.csv",paths)
    write_csv(RESULTS/"kaggle_bracket_validation.csv",audits)
    write_json(RESULTS/"kaggle_bracket_manifest.json",dict(seasons=len(audits),teams=len(teams_out),slots=len(slots_out),
        reference_disagreements=sum(not r["reference_slot_matches"] for r in paths),
        site_policy="Contemporaneous independently verified site assignments only.",source=PAGE,
        outcomes_read=False))


if __name__=="__main__":
    main()
