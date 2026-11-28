"""Independently compare pinned reconstructed topology with announced graphs."""
import pandas as pd

from bracket import Bracket, Node, canonical, graph_data
from phase6 import CB, KAGGLE, KEY, OUT, P5_EXPANSION, RELEASE, RESTRICTED_YEARS, SOURCE, h, js, output, read, restrict_rows, write_json

ANNOUNCED=RELEASE/"brackets"
SOURCES=[ANNOUNCED/f"announced_{s}.csv" for s in ("nodes","teams","sites")]
ROUNDS={"play_in":0,"r64":1,"r32":2,"s16":3,"e8":4,"f4":5,"final":6}


def nodes_by_descendants(g):
    return {tuple(sorted(g.leaves[n.slot])):n for n in g.nodes}


def main():
    exp={r["path"]:r for r in js(P5_EXPANSION)["canonical_artifacts"]}
    checked=[]
    for p in SOURCES:
        row=exp[str(p.relative_to(CB))]
        assert row["sha256"]==h(p) and row["bytes"]==p.stat().st_size
        checked.append(row)
    original,field,site=map(read,SOURCES)
    assert set(original.season)==set(field.season)==set(site.season)==set(RESTRICTED_YEARS)
    assert not original.duplicated(["season","slot_id"]).any()
    assert not field.duplicated(KEY).any()
    assert not site.duplicated(["season","slot_id"]).any()
    graphs=graph_data()
    seed=read(KAGGLE/"team_crosswalk.csv",["season","macfax_team_id","kaggle_team_id","status"])
    matched=seed[seed.status.eq("matched")]
    identity={(r.season,int(r.kaggle_team_id)):r.macfax_team_id for r in matched.itertuples()}
    source_seed_rows=list(restrict_rows(SOURCE/"MNCAATourneySeeds.csv"))
    source_seeds={(int(r["Season"]),r["Seed"]):identity[int(r["Season"]),int(r["TeamID"])] for r in source_seed_rows}
    assert len(source_seeds)==len(source_seed_rows)==1070
    for y,(_,teams,_) in graphs.items():
        assert {r.kaggle_seed:r.team_id for r in teams.itertuples()}=={k:team for (yr,k),team in source_seeds.items() if yr==y}
    rows=[]
    for y in RESTRICTED_YEARS:
        reconstructed,teams,slots=graphs[y]
        old=original[original.season.eq(y)]
        oteams=field[field.season.eq(y)]
        merged=teams.merge(oteams,on=KEY,validate="one_to_one")
        assert len(merged)==len(teams)==len(oteams)
        assert merged.seed_x.eq(merged.seed_y).all()
        assert merged.region_x.map(canonical).eq(merged.region_y.map(canonical)).all()
        assert merged.play_in_slot.notna().eq(merged.opening_round_assignment.notna()).all()
        legacy=Bracket(reconstructed.teams,[
            Node(r.slot_id,ROUNDS[r.stage],r.input_a.removeprefix("team:"),r.input_b.removeprefix("team:"))
            for r in old.itertuples()])
        left,right=nodes_by_descendants(reconstructed),nodes_by_descendants(legacy)
        assert set(left)==set(right)
        original_site=site[site.season.eq(y)].set_index("slot_id")
        now=slots.set_index("slot")
        def present(s):
            return s if pd.notna(s) else ""
        for shape,n in left.items():
            other=right[shape]
            assert n.stage==other.stage
            assert {tuple(sorted(reconstructed.leaves[sibling])) for sibling in (n.a,n.b)}=={
                    tuple(sorted(legacy.leaves[sibling])) for sibling in (other.a,other.b)}
            assert present(now.loc[n.slot,"scheduled_site"])==present(original_site.loc[other.slot,"scheduled_site"])
            assert present(now.loc[n.slot,"site_options"])==present(original_site.loc[other.slot,"candidate_sites"])
        rows.append(dict(season=y,entrant_parity=len(merged),matched_slot_subtrees=len(left),seed_region_round_and_site_parity=True))
    output(OUT/"independent_topology_parity.csv",pd.DataFrame(rows))
    write_json(OUT/"announced_input_manifest.json",dict(sources=checked,seasons=len(rows),verified_slots=sum(r["matched_slot_subtrees"] for r in rows)))


if __name__=="__main__":
    main()
