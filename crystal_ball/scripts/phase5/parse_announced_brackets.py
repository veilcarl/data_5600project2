"""Build historically announced slots and validate field parity without outcome inputs."""
from collections import Counter

from common import RAW, RESULTS, DEVELOPMENT, TeamIndex, is_true, normalized, read_evidence, write_csv, write_json

SEED_ORDER = (1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15)


def build(season, evidence, index):
    teams, nodes, sites, identity = [], {}, [], []

    def node(slot, stage, label, region, inputs, site="", options=""):
        if slot in nodes:
            raise ValueError(f"Duplicate slot: {slot}")
        nodes[slot] = dict(season=season, slot_id=slot, stage=stage, announced_round_label=label, region=region,
                           input_a=inputs[0], input_b=inputs[1], winner_to="", source=evidence["source"])
        if site or options:
            sites.append(dict(season=season, slot_id=slot, scheduled_site=site, candidate_sites=options,
                              site_status="scheduled" if site else "site_options_only", source=evidence["source"]))
        return slot

    region_roots = {}
    for region, fixtures in evidence["regions"].items():
        key = normalized(region)
        entries = fixtures["entries"]
        if len(entries) != 16:
            raise ValueError(f"Expected all 16 seeds in {season} {region}")
        regional_slots = []
        for placement, (seed, entry) in enumerate(zip(SEED_ORDER, entries, strict=True)):
            addition = entry if isinstance(entry, list) else [entry]
            if len(addition) not in {1, 2}:
                raise ValueError("Invalid number of teams in seed slot")
            raw_inputs = []
            slot = f"{key}-seed{seed:02d}"
            for i, name in enumerate(addition, 1):
                team_id = index.resolve(season, name)
                raw_inputs.append(f"team:{team_id}")
                row = dict(season=season, team_id=team_id, announced_name=name, seed=seed, region=region,
                           slot_id=slot, round_of_64_slot_id=f"{key}-r64-{1 + placement // 2}", opening_round_assignment=slot if len(addition) == 2 else "",
                           selection_date=evidence["selection_date"], publication_date=evidence["publication_date"],
                           source=evidence["source"], source_kind=evidence["source_kind"])
                teams.append(row)
                identity.append(dict(season=season, source_name=name, team_id=team_id, region=region,
                                     method="unique historical name or reviewed alias"))
            if len(addition) == 2:
                label = "Opening Round" if season <= 2010 else "First Four"
                regional_slots.append(node(slot, "play_in", label, region, raw_inputs,
                                           evidence.get("opening_round_site", ""),
                                           evidence.get("opening_round_site_options", "")))
            else:
                regional_slots.append(raw_inputs[0])

        for stage, label in (("r64", "Second Round" if season == 2013 else "First Round"),
                             ("r32", "Third Round" if season == 2013 else "Second Round"),
                             ("s16", "Regional Semifinal"), ("e8", "Regional Final")):
            pairs = zip(regional_slots[::2], regional_slots[1::2], strict=True)
            building = []
            for n, pair in enumerate(pairs, 1):
                site = fixtures["regional_site"] if stage in {"s16", "e8"} else ""
                if fixtures.get("sites") and stage in {"r64", "r32"}:
                    site = fixtures["sites"][(n - 1) // 2 if stage == "r64" else n - 1]
                if stage == "r32" and "second_round_site" in evidence:
                    site = evidence["second_round_site"]
                options = evidence.get("first_round_site_options", "") if stage == "r64" and not site else ""
                building.append(node(f"{key}-{stage}-{n}", stage, label, region, pair, site, options))
            regional_slots = building
        region_roots[region] = regional_slots[0]

    semifinals = []
    utilized = [r for pair in evidence["semifinal_pairs"] for r in pair]
    if len(utilized) != 4 or set(utilized) != set(region_roots):
        raise ValueError("Invalid regional semifinal assignment")
    for n, (region_a, region_b) in enumerate(evidence["semifinal_pairs"], 1):
        semifinals.append(node(f"final-four-{n}", "f4", "National Semifinal", f"{region_a} | {region_b}",
                               (region_roots[region_a], region_roots[region_b]), evidence["final_site"]))
    node("championship", "final", "National Championship", "", semifinals, evidence["final_site"])

    for slot, row in nodes.items():
        for edge in (row["input_a"], row["input_b"]):
            if edge in nodes:
                if nodes[edge]["winner_to"]:
                    raise ValueError(f"Slot feeds multiple nodes: {edge}")
                nodes[edge]["winner_to"] = slot
            elif not edge.startswith("team:"):
                raise ValueError(f"Missing input node: {edge}")

    expected = {r["team_id"]: (int(float(r["tournament_seed"])), is_true(r["first_four"]))
                for r in index.by_year[season] if is_true(r["made_tournament"])}
    found = {r["team_id"]: (r["seed"], bool(r["opening_round_assignment"])) for r in teams}
    if len(found) != len(teams) or found != expected:
        differences = [i for i in set(found)|set(expected) if found.get(i) != expected.get(i)]
        raise ValueError(f"Field, seeds or play-ins disagree in {season}: {sorted(differences)}")
    counts = Counter(r["stage"] for r in nodes.values())
    if counts != dict(play_in=1 if season <= 2010 else 4, r64=32, r32=16, s16=8, e8=4, f4=2, final=1):
        raise ValueError(f"Invalid tournament graph: {counts}")
    leaves = Counter(e for row in nodes.values() for e in (row["input_a"], row["input_b"]) if e.startswith("team:"))
    if leaves != Counter({f"team:{team_id}": 1 for team_id in expected}):
        raise ValueError("Entrants must appear once as a leaf")
    for start in nodes:
        visited = set()
        current = start
        while current != "championship":
            if current in visited or current not in nodes:
                raise ValueError(f"Cycle or missing routing at {start}")
            visited.add(current)
            current = nodes[current]["winner_to"]
    return teams, list(nodes.values()), sites, identity


def main():
    index = TeamIndex()
    teams, nodes, sites, identities, coverage = [], [], [], [], []
    editions = read_evidence("announced_bracket_evidence.json")
    for season in DEVELOPMENT:
        edition = editions.get(str(season))
        if edition is None:
            coverage.append(dict(season=season, teams=0, slots=0, exact_sites=0, site_options=0,
                                 status="announced_field_not_acquired", source=""))
            continue
        field, slots, scheduled, id_matches = build(season, edition, index)
        teams.extend(field)
        nodes.extend(slots)
        sites.extend(scheduled)
        identities.extend(id_matches)
        exact = sum(row["site_status"] == "scheduled" for row in scheduled)
        coverage.append(dict(season=season, teams=len(field), slots=len(slots), exact_sites=exact,
                             site_options=len(scheduled) - exact, status="validated", source=edition["source"]))
    write_csv(RAW / "processed/bracket_teams.csv", teams)
    write_csv(RAW / "processed/bracket_nodes.csv", nodes)
    write_csv(RAW / "processed/bracket_sites.csv", sites)
    write_csv(RESULTS / "bracket_season_coverage.csv", coverage)
    write_csv(RESULTS / "bracket_identity_matching.csv", identities)
    write_json(RESULTS / "bracket_manifest.json",
               dict(validated_seasons=sorted(map(int, editions)), field_rows=len(teams), graph_slots=len(nodes),
                    source_evidence="data/raw/phase5/evidence/announced_bracket_evidence.json",
                    validation="Seed and play-in parity with v3; only announced left/right slot routing and sites"))


if __name__ == "__main__":
    main()
