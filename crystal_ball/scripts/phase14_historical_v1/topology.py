"""Reconcile potential bracket trees to Phase 6 and selection-era NCAA layouts."""
from collections import defaultdict
import re
import subprocess

import pandas as pd

from common14 import AUDIT, CB, DEV, EXP, HIST, KEY, KAGGLE, anchored, hashes, js, normalized, output, read_projected, sha, v3, write_json
from kaggle_brackets import stage, validate_graph, region_name
from parse_announced_brackets import SEED_ORDER
from polls import Names
from scores import inventory

# Pinned single-page announcement copies reviewed without accessing live result pages.
DOCS={
 2022:("2022",145,("West","East"),("South","Midwest"),"2022-03-13"),
 2023:("2023_announced",212,("South","East"),("Midwest","West"),"2023-03-12"),
 2024:("2024",230,("East","West"),("South","Midwest"),"2024-03-17"),
 2025:("2025_ovc",201,("South","West"),("East","Midwest"),"2025-03-16"),
 2026:("2026_announced",175,("East","South"),("West","Midwest"),"2026-03-15"),
}
# The OVC PDF prints blank lines for four play-in winners. Read the contemporaneous
# slate in its inset and reconcile locations with the pre-first-game supplementary PDF.
PLAY_2025={("South",16):"Alabama St./Saint Francis U",("South",11):"San Diego St./North Carolina",
           ("East",16):"American/Mount St. Mary's",("Midwest",11):"Texas/Xavier"}
ALIASES={"txsouthern":"Texas Southern","txamcc":"Texas A&M Corpus Chris",
         "amcorpuschristi":"Texas A&M Corpus Chris","ncst":"NC State",
         "pvamu":"Prairie View A&M","how":"Howard","miaoh":"Miami (OH)",
         "miamiohio":"Miami (OH)","fau":"Florida Atlantic","flaatlantic":"Florida Atlantic",
         "fdu":"Fairleigh Dickinson","csufullerton":"Cal St. Fullerton",
         "southeastmost":"Southeast Missouri St.","colofcharleston":"Charleston",
         "northernky":"Northern Kentucky","westernky":"Western Kentucky","grambling":"Grambling St.",
         "saintfrancisu":"Saint Francis","omaha":"Nebraska Omaha","siuedwardsville":"SIU Edwardsville",
         "calbaptist":"Cal Baptist","longisland":"LIU"}

SLOT_PATTERN=r"1[0-6]|[1-9]"

def originals():
    frames={
      "seasons":read_projected(KAGGLE/"MSeasons.csv",["Season","RegionW","RegionX","RegionY","RegionZ"]),
      "seeds":read_projected(KAGGLE/"MNCAATourneySeeds.csv",["Season","Seed","TeamID"],{"TeamID":str}),
      "slots":read_projected(KAGGLE/"MNCAATourneySlots.csv",["Season","Slot","StrongSeed","WeakSeed"]),
    }
    known=read_projected(EXP/"kaggle/2026/team_crosswalk.csv",["season","kaggle_team_id","macfax_team_id","status"],
                         {"kaggle_team_id":str,"macfax_team_id":str})
    dated={(r.season,r.kaggle_team_id):r.macfax_team_id for r in known[known.status.eq("matched")].itertuples()}
    by_k=defaultdict(set)
    for (_,kid),team in dated.items():
        by_k[kid].add(team)
    stable={kid:next(iter(teams)) for kid,teams in by_k.items() if len(teams)==1}
    return frames,dated,stable

def year_sources(frames,year):
    records=frames["seeds"][frames["seeds"].Season.eq(year)]
    seeds={r.Seed:r.TeamID for r in records.itertuples()}
    games=frames["slots"][frames["slots"].Season.eq(year)]
    nodes={r.Slot:(r.StrongSeed,r.WeakSeed) for r in games.itertuples()}
    region=frames["seasons"][frames["seasons"].Season.eq(year)].iloc[0]
    regions={c:region_name(region["Region"+c]) for c in "WXYZ"}
    assert len(seeds)==len(records) and len(nodes)==len(games)
    validate_graph(seeds,nodes,"R6CH")
    return seeds,nodes,regions

def split_main(text,year,edge):
    sides=[[],[]]
    active=False
    for line in text.splitlines():
        l=re.match(fr"^ {{0,22}}({SLOT_PATTERN}) +(?P<name>(?=\D).+)",line)
        if not active and not (l and l[1]=="1"):
            continue
        active=True
        if l:
            name=re.split(r" {3,}",l["name"])[0].strip()
            if name and not name.isnumeric():
                sides[0].append((int(l[1]),name))
        tail=line[edge:].strip()
        if not tail:
            continue
        chunks=re.split(r" {3,}",tail)
        offset=-2 if year==2026 else -1
        if len(chunks)>=2 and re.fullmatch(SLOT_PATTERN,chunks[offset]):
            tail=" ".join(chunks[-2:])
        else:
            tail=chunks[-1]
        if year==2026:
            match=re.match(fr"^({SLOT_PATTERN}) +(.+)",tail)
            if match:
                sides[1].append((int(match[1]),match[2]))
        else:
            match=re.match(fr"^(.+?) +({SLOT_PATTERN})$",tail)
            if match:
                sides[1].append((int(match[2]),match[1]))
    return sides

def doc_slots(year):
    name,edge,left,right,date=DOCS[year]
    path=AUDIT/"documents"/f"{name}.pdf"
    text=subprocess.check_output(["pdftotext","-layout",str(path),"-"],text=True)
    sides=split_main(text,year,edge)
    seed_order=tuple(SEED_ORDER)
    regions={}
    if year==2025:
        extra=subprocess.check_output(["pdftotext","-layout",str(AUDIT/"documents/2025.pdf"),"-"],text=True)
        def explicit_2025_seed(value):
            n=normalized(value)
            return n.replace("saintfrancisu","saintfrancis")
        assert all(explicit_2025_seed(v) in explicit_2025_seed(extra) for v in PLAY_2025.values())
    for slots,pair in zip(sides,(left,right),strict=True):
        i=0
        for region in pair:
            assert re.search(fr"\b{region}\b",text,flags=re.I),region
            cells=[]
            for n in seed_order:
                if year==2025 and (region,n) in PLAY_2025:
                    label=PLAY_2025[region,n]
                else:
                    seed,label=slots[i]
                    i+=1
                    assert seed==n,(year,region,n,seed)
                values=re.split(fr"/|\s+vs\s+{n}\s+",label.strip(),flags=re.I)
                clean=[re.sub(r"\s*\(\d+\s*-\s*\d+\)\s*$","",v).strip() for v in values]
                cells.append((n,clean))
            regions[region]=cells
        assert i==len(slots),(year,i,len(slots))
    return regions,(left,right),path,date

def candidate_ids(value,year,v3_names,national):
    v="Miami (FL)" if year==2022 and normalized(value)=="miami" else ALIASES.get(normalized(value),value)
    direct=v3_names.resolve(year,v)
    if direct:
        return {direct}
    k=normalized(v)
    variants={k,k.replace("st","state"),k.replace("saint","st"),k.replace("st","saint"),
              k.removesuffix("ca"),k.removesuffix("nc"),k.replace("uccalifornia","uc"),k.replace("unc","northcarolina"),
              k.replace("colof","collegeof"),k.replace("mt","mount"),k.replace("samhouston","samhoustonstate")}
    return {r.team_id for r in national.itertuples() if {normalized(r.team),normalized(r.team_slug)}&variants}

def route(feeds,leaves):
    graph,_=validate_graph(leaves,feeds,"R6CH")
    return set(graph.values())

def documentary_route(doc_regions,pairs,mac):
    leaves={t:t for t in mac.values()}
    feeds={}
    win={}
    for region,cells in doc_regions.items():
        heap=[]
        for seed,names in cells:
            l=[mac[region,seed,n] for n in names]
            if len(l)==2:
                slot=f"doc_{region}_0_{seed}"
                feeds[slot]=tuple(l)
                heap.append(slot)
            else:
                heap.extend(l)
        for rnd in range(1,5):
            upd=[]
            for i,(a,b) in enumerate(zip(heap[::2],heap[1::2],strict=True)):
                slot=f"doc_{region}_{rnd}_{i}"
                feeds[slot]=(a,b)
                upd.append(slot)
            heap=upd
        win[region]=heap[0]
    for i,(a,b) in enumerate(pairs):
        feeds[f"doc_ff{i}"]=(win[a],win[b])
    feeds["R6CH"]=("doc_ff0","doc_ff1")
    return route(feeds,leaves)

def main():
    _,pins=anchored()
    src,dated,stable=originals()
    source_inv=read_projected(EXP/"kaggle/2026/dataset_file_inventory.csv",["file","sha256"]).set_index("file")
    for name in ("MNCAATourneySeeds.csv","MNCAATourneySlots.csv","MSeasons.csv"):
        assert sha(KAGGLE/name)==source_inv.at[name,"sha256"]

    national=v3()
    field=inventory(national,DEV+HIST).merge(national,on=KEY,validate="one_to_one")
    names=Names(national)
    anchor=EXP/"kaggle/2026"
    devteam=read_projected(anchor/"bracket_teams.csv",KEY+["kaggle_seed","region","seed"],{"team_id":str})
    devslot=read_projected(anchor/"bracket_slots.csv",["season","slot","game_round","input_a","input_b"],{"input_a":str,"input_b":str})
    art=js(CB/"results/phase5_expansion_v1/expansion_manifest.json")["canonical_artifacts"]
    exp_hashes={a["path"]:a["sha256"] for a in art}
    for p in ("bracket_teams.csv","bracket_slots.csv","team_crosswalk.csv"):
        f=anchor/p
        assert sha(f)==exp_hashes[str(f.relative_to(CB))]
    replay=[]
    for y in DEV:
        seeds,nodes,regions=year_sources(src,y)
        lookup={k:dated[y,kid] for k,kid in seeds.items()}
        t=devteam[devteam.season.eq(y)]
        s=devslot[devslot.season.eq(y)]
        team_map={r.kaggle_seed:(r.team_id,r.region,r.seed) for r in t.itertuples()}
        seen={k:(val,regions[k[0]],int(k[1:3])) for k,val in lookup.items()}
        assert team_map==seen
        pinned={r.slot:(r.game_round,{r.input_a,r.input_b}) for r in s.itertuples()}
        obtained={k:(stage(k),{lookup.get(v,v) for v in edges}) for k,edges in nodes.items()}
        assert pinned==obtained
        replay.append(dict(season=y,entrants=len(t),matched_entrants=len(seen),slots=len(s),matched_slots=len(pinned)))
    output(AUDIT/"development_topology_replay.csv",pd.DataFrame(replay))

    histories=[]
    teams=[]
    slots=[]
    identity=[]
    evidence=[]
    document_meta=js(AUDIT/"documents/document_attempts.json")|js(AUDIT/"documents/additional_attempts.json")
    document_meta["2025_ovc"]=next(m for m in js(AUDIT/"documents/ovc_attempts.json") if "sha256" in m)
    for y in HIST:
        seeds,nodes,regions=year_sources(src,y)
        dt=field[field.season.eq(y)]
        by_seed={seed:set(g.team_id) for seed,g in dt.groupby("tournament_seed")}
        nslots=defaultdict(list)
        for k,kid in seeds.items():
            nslots[regions[k[0]],int(k[1:3])].append((k,kid))
        doc,paired,doc_file,day=doc_slots(y)
        lab=doc_file.stem
        meta=document_meta[lab]
        assert sha(doc_file)==meta["sha256"] and meta["metadata"][-1].split()[-1]=="1"
        lookup={}
        matched_doc={}
        issues=0
        for region,blocks in doc.items():
            for seed,teamnames in blocks:
                dt_seed=dt[dt.tournament_seed.eq(seed)]
                mapped={}
                for label in teamnames:
                    ids=candidate_ids(label,y,names,dt_seed)&by_seed[seed]
                    if len(ids)!=1:
                        identity.append(dict(season=y,region=region,seed=seed,source_name=label,team_id=None,
                                             status="unresolved_document_name",matches=len(ids)))
                        issues+=1
                        continue
                    found=next(iter(ids))
                    mapped[label]=found
                    matched_doc[region,seed,label]=found
                available=set(mapped.values())
                remaining=available.copy()
                unmatched=[]
                for key,kid in nslots[region,seed]:
                    who=stable.get(kid)
                    if who in remaining:
                        lookup[key]=who
                        remaining.remove(who)
                    elif who is None or who not in by_seed[seed]:
                        unmatched.append(key)
                    else:
                        identity.append(dict(season=y,region=region,seed=seed,source_name=None,team_id=who,
                                            status="conflicting_legacy_identity",matches=0))
                        issues+=1
                if len(remaining)==len(unmatched)==1:
                    key=unmatched[0];who=remaining.pop()
                    lookup[key]=who
                    identity.append(dict(season=y,region=region,seed=seed,source_name=next(k for k,v in mapped.items() if v==who),
                                        team_id=who,status="new_unique_announcement_seed_region",matches=1))
        paired_source={frozenset(regions[c] for c in n[2:]) for n in nodes if stage(n)==5}
        paired_doc={frozenset(p) for p in paired}
        assert paired_source==paired_doc
        resolved=len(lookup)
        full=resolved==len(set(lookup.values()))==len(seeds)==len(matched_doc)==68 and not issues
        substantive=0
        if full:
            assert set(lookup.values())==set(dt.team_id)
            reconstructed=route(nodes,lookup)
            corroborated=documentary_route(doc,paired,matched_doc)
            assert reconstructed==corroborated
            substantive=len(corroborated)
            for k,who in lookup.items():
                teams.append(dict(season=y,team_id=who,region=regions[k[0]],seed=int(k[1:3])))
            for n,(a,b) in nodes.items():
                slots.append(dict(season=y,slot=n,stage=stage(n),a=lookup.get(a,a),b=lookup.get(b,b)))
        histories.append(dict(season=y,field_expected=len(dt),source_entrants=len(seeds),source_slots=len(nodes),
                              resolved_canonical_entrants=resolved,document_names_resolved=len(matched_doc),
                              independently_verified_slots=substantive,announced_topology_verified=full))
        evidence.append(dict(season=y,source_date=day,field_path=str(doc_file.relative_to(CB)),sha256=sha(doc_file),
                         source_url=meta["url"],metadata=meta["metadata"],
                         semifinal_regions=[list(p) for p in paired],
                         supplemental="2025.pdf pre-tip play-in destination labels" if y==2025 else ""))
    output(AUDIT/"historical_topology_coverage.csv",pd.DataFrame(histories))
    output(AUDIT/"bracket_identity_resolution.csv",pd.DataFrame(identity,columns=["season","region","seed","source_name","team_id","status","matches"]))
    if teams and slots:
        output(AUDIT/"unreleased_bracket_teams.csv",pd.DataFrame(teams))
        output(AUDIT/"unreleased_bracket_slots.csv",pd.DataFrame(slots))
    write_json(AUDIT/"topology_audit.json",dict(
        documents=evidence,number_independently_verified=sum(d["announced_topology_verified"] for d in histories),
        development_replay_entrants=sum(d["matched_entrants"] for d in replay),
        development_replay_slots=sum(d["matched_slots"] for d in replay),
        source_hashes=hashes([KAGGLE/(name+".csv") for name in
            ("MNCAATourneySeeds","MNCAATourneySlots","MSeasons")]),
        rights="Local approved competition data and local noncommercial source verification only. Retain NCAA and publisher notices.",
        read_only_sources=True,reserved_outcomes_used=False))

if __name__=="__main__":
    main()
