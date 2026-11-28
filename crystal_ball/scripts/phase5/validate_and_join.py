"""Cross-package validation and acquisition manifests. Never writes to the model inputs."""
import collections

from common import CB, RAW, REFERENCE, RESULTS, DEVELOPMENT, ROOT, digest, read_csv, read_evidence, read_reference, write_csv, write_json

ACCESS = "2026-11-27"


def file_record(path):
    return dict(path=str(path.relative_to(CB)), bytes=path.stat().st_size, sha256=digest(path))


def verify_outputs():
    polls = list(read_csv(RAW / "processed/ap_polls.csv"))
    assert len({(r["season"], r["kind"], r["team_id"]) for r in polls}) == len(polls)
    assert {int(r["season"]) for r in polls} == set(DEVELOPMENT)
    assert all(r["rank"] or r["ranking_status"] != "unranked" or r["poll_completeness"] == "complete" for r in polls)
    ranks = list(read_csv(RESULTS / "week6_live_verification.csv"))
    assert {int(r["season"]) for r in ranks} == set(DEVELOPMENT)
    pilot = list(read_csv(RESULTS / "kill_shot_pilot_games.csv"))
    assert len(pilot) == len({r["game_id"] for r in pilot}) == 60
    for row in pilot:
        have_counts = all(row[k] != "" for k in ("home_kill_shots", "away_kill_shots"))
        assert have_counts == (row["result"] == "valid")
    boxes = list(read_csv(RESULTS / "player_box_coverage.csv"))
    assert {int(r["season"]) for r in boxes} == set(range(2005, 2022))
    assert all(int(r["legacy_matched"]) == int(r["player_rows"]) for r in boxes)
    assert all(not int(r["legacy_disagree"]) for r in boxes)
    graph = list(read_csv(RAW / "processed/bracket_nodes.csv"))
    assert {(int(r["season"]), r["slot_id"]) for r in graph if r["winner_to"] == ""} == {
        (y, "championship") for y in {int(r["season"]) for r in graph}}
    assert all(not {"champion", "winner_id", "actual_opponent"}.intersection(row) for row in graph)
    return dict(poll_rows=len(polls), bracket_nodes=len(graph), replay=collections.Counter(r["result"] for r in pilot),
                boxes=sum(map(lambda r: int(r["player_rows"]), boxes)))


def provenance():
    sources = set()

    def add(package, material, url, use, access="document_or_metadata_verified"):
        if url:
            sources.add((package, material, url, use, access))

    for source_id, note in read_reference("document_sources.json").items():
        add("A", source_id, note["url"], note["rights"], "cached_pdf")
    for item in read_evidence("ap_evidence.json").values():
        for key in ("preseason_source","week6_source","votes_source"):
            add("A", key, item.get(key), "Dated factual record for private coursework; copyright material kept local.")
    for item in read_evidence("announced_bracket_evidence.json").values():
        add("A", "announced field", item["source"], "Historical factual slots only, with local evidence and documented field validation.")
    for note in read_reference("forecast_cutoffs.json").values():
        add("Timing", "scheduled bracket announcement", note["source"], "Public schedule for cutoff corroboration.")
    for note in read_reference("broadcast_timing_evidence.json").values():
        add("Timing", "scheduled bracket announcement", note["source"], "Public schedule for cutoff corroboration.")
    add("B", "read-only local PostgreSQL", "local:macfax", "Local exports; raw and manifests are private.", "queried")
    add("D", "archive scoring arrays", "local:data/raw/macfax.dump", "Offline archive, no PostgreSQL restore target.", "streamed")
    for item in read_evidence("conference_evidence.json"):
        add("C", "league tournament history", item["source"], "Pilot factual classification and rounds.")
        add("C", "automatic qualifier", item.get("bid_source"), "Pilot factual qualifier adjudication.")
        for url in item.get("exceptions", {}).values():
            add("C", "cancellation evidence", url, "Pilot factual advancement decision.")
    for row in read_reference("scoring_repair_findings.json"):
        add("D", "repair investigation", row["source"], "Read-only comparison; no scored event altered.")
    for item in read_evidence("coaching_evidence.json"):
        add("E", "coach assignment", item["source"], "Approved small factual pilot.")
        add("E", "prior career history", item["career_source"], "Chronology limited to completed prior seasons.")
    for item in read_evidence("height_evidence.json"):
        add("F", "historical measurements", item["roster"], "Season-specific facts kept local.")
        add("F", "independent same-season game anchor", item["box_source"], "Identity and date corroboration only.")
    add("G", "external historical impact method", "https://blog.evanmiya.com/p/bayesian-performance-rating",
        "Public methodology checked; comparable original Selection Sunday snapshots and usage rights unverified.", "documentation_only")
    add("A/C/E", "Kaggle 2021 file listing and educator terms",
        "https://www.kaggle.com/competitions/ncaam-march-mania-2021/rules",
        "Exact edition terms and authenticated files unverified. Anonymous API listing HTTP 401.", "blocked")
    add("A/C/E", "Kaggle 2026 academic use clause",
        "https://www.kaggle.com/competitions/march-machine-learning-mania-2026/rules",
        "Academic use allowed with rules and controls on sharing. Anonymous API listing HTTP 401; no files acquired.",
        "terms_verified_files_blocked")
    add("A", "legacy source restrictions", "https://www.sports-reference.com/data_use.html",
        "Vendor terms restrict prediction-model use. Independent NCAA and school-based reconstruction used.")
    return (dict(package=p, material=m, source_url=u, permitted_scope=s, access_status=a, audit_date=ACCESS)
            for p,m,u,s,a in sorted(sources))


def main():
    verified = verify_outputs()
    write_csv(RESULTS / "source_provenance.csv", provenance())
    manifests = [path for path in sorted(RESULTS.glob("*")) if path.name != "acquisition_manifest.json"]
    planned_cache = sorted(path for path in RAW.rglob("*") if path.is_file())
    references = sorted(path for path in REFERENCE.glob("*.json"))
    scripts = sorted(path for path in (CB / "scripts/phase5").iterdir() if path.suffix in {".py", ".sql"})
    evidence = sorted((RAW / "evidence").glob("*.json"))
    write_json(RESULTS / "acquisition_manifest.json",
               dict(as_of=ACCESS, development=list(DEVELOPMENT), acquired_2020_for_continuity_only=True,
                    reserved_tournament_outcomes_used=False, verified=verified, sources="source_provenance.csv",
                    modeling_dataset_sha256=digest(ROOT / "data/processed/champion_checklist_v3.csv"),
                    results=[file_record(path) for path in manifests], scripts=[file_record(p) for p in scripts],
                    reference=[file_record(p) for p in references], reviewed_evidence=[file_record(p) for p in evidence],
                    local_cache=[file_record(p) for p in planned_cache],
                    public_downloads=3, kaggle_metadata_requests=2, kaggle_payload_files_acquired=0,
                    total_private_file_bytes=sum(path.stat().st_size for path in planned_cache)))


if __name__ == "__main__":
    main()
