"""Compile independently verified new bracket fields and retain legacy outputs."""
from paths import DEVELOPMENT, OLD, RAW, RESULTS, digest, paragraphs, write_csv, write_json
from bracket_documents import PATH
from common import TeamIndex
from parse_announced_brackets import build


def main():
    dest=RAW/"brackets"
    evidence=paragraphs(dest/"announced_evidence.json")
    original=paragraphs(OLD/"evidence/announced_bracket_evidence.json")
    coverage, all_teams, all_nodes, all_sites, ids = [], [], [], [], []
    index=TeamIndex()
    aliases={"liubrooklyn":"LIU","miami":"Miami (FL)","collegeofcharleston":"Charleston"}
    index.aliases["all"].update({key:value for key,value in aliases.items() if key not in index.aliases["all"]})
    for year in DEVELOPMENT:
        y=str(year)
        if y not in evidence and y not in original:
            coverage.append(dict(season=year,status="still_unresolved",entrants=0,slots=0,scheduled_sites=0,site_options=0,source=""))
            continue
        data=evidence.get(y,original.get(y))
        teams,nodes,sites,identity=build(year,data,index)
        if year in (2011,2012):
            for row in nodes:
                historical={"r64":"Second Round","r32":"Third Round"}
                if row["stage"] in historical:
                    row["announced_round_label"]=historical[row["stage"]]
        coverage.append(dict(season=year,status="validated_new" if y in evidence else "validated_previous",
                        entrants=len(teams),slots=len(nodes),scheduled_sites=sum(bool(r["scheduled_site"]) for r in sites),
                        site_options=sum(bool(r["candidate_sites"]) for r in sites),source=data["source"]))
        all_teams.extend(teams)
        all_nodes.extend(nodes)
        all_sites.extend(sites)
        ids.extend(identity)
    files={"teams":all_teams,"nodes":all_nodes,"sites":all_sites,"identity":ids}
    for name,rows in files.items():
        write_csv(dest/f"announced_{name}.csv",rows)
    write_csv(RESULTS/"announced_bracket_coverage.csv",coverage)
    write_json(RESULTS/"announced_bracket_manifest.json",dict(
        entrants=len(all_teams),slots=len(all_nodes),seasons_valid=len(original)+len(evidence),
        new_seasons=list(evidence),source_documents={y:paragraphs(PATH/f"{y}.json") for y in evidence},
        evidence_sha256=digest(dest/"announced_evidence.json"),method="Original announced pairings only. v3 seed and play-in parity and graph topology validated."))


if __name__=="__main__":
    main()
