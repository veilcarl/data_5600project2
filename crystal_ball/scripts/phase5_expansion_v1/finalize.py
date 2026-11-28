"""Cross-validate release artifacts, hash schemas and record all source scopes."""
from collections import Counter
from pathlib import Path
import csv

from paths import CB, DEVELOPMENT, GAMES, OLD, RAW, REFERENCE, RESULTS, V3, budget, digest, is_true, paragraphs, read_csv, write_csv, write_json
from kaggle_core import DEST, PAGE, RULES

LEGACY=CB/"results/phase5_acquisition/acquisition_manifest.json"
NAME="expansion_manifest.json"
SCRIPTS=Path(__file__).resolve().parent
TESTS=CB/"tests/phase5_expansion_v1"


def describe(path):
    return dict(path=str(path.relative_to(CB)),bytes=path.stat().st_size,sha256=digest(path))


def protected_baseline():
    prior=paragraphs(LEGACY)
    checked=[]
    for label in ("results","scripts","reference","reviewed_evidence","local_cache"):
        for entry in prior.get(label,[]):
            path=CB/entry["path"]
            if not path.is_file() or digest(path)!=entry["sha256"]:
                raise ValueError(f"Earlier Phase 5 baseline changed: {entry['path']}")
            checked.append(entry["path"])
    if digest(V3)!=prior["modeling_dataset_sha256"]:
        raise ValueError("v3 checksum no longer matches the original acquisition manifest")
    return len(checked)


def validate():
    cut={r["game_id"]:r for r in read_csv(RAW/"cutoff/eligibility.csv")}
    replay=list(read_csv(RAW/"scoring/game_scoring_coverage.csv"))
    assert len(cut)==len(replay)==81926 and {r["game_id"] for r in replay}==set(cut)
    counts=Counter(r["decision"] for r in cut.values())
    assert counts==dict(include=81746,unresolved=175,exclude=5)
    for row in replay:
        assert is_true(row["strict_include"])==is_true(cut[row["game_id"]]["strict_include"])
        have=all(row[k]!="" for k in ("home_kill_shots","away_kill_shots","home_max_run","away_max_run"))
        assert have==(row["replay_status"]=="valid")
    conflicts=list(read_csv(RAW/"scoring/prior_numeric_conflicts.csv"))
    assert len(conflicts)==483 and all(r["expansion_resolution"] for r in conflicts)
    ap=list(read_csv(RAW/"ap/independent_ap_predictors.csv"))
    pq=list(read_csv(RAW/"player/team_player_quality_features.csv"))
    ref=list(read_csv(RAW/"ratings/strict_rating_prototype.csv"))
    def keyed(frame,extra=()):
        identities=[(int(r["season"]),r["team_id"],*(r[k] for k in extra)) for r in frame]
        assert len(identities)==len(set(identities))
        assert {r[0] for r in identities}==set(DEVELOPMENT)
        return set(identities)
    assert keyed(ap)==keyed(pq)==keyed(ref)
    for row in pq:
        assert bool(row["best_pq200"])==is_true(row["general_dual_90"])
        assert bool(row["true_nonstarter_pq1_per40"])==is_true(row["starter_dual_90"])
    assert sum(int(r["d1_games"]) for r in ref)==2*counts["include"]
    brackets=list(read_csv(DEST/"bracket_teams.csv"))
    assert len(keyed(brackets))==1070
    assert len(list(read_csv(DEST/"bracket_slots.csv")))==1054
    coach=list(read_csv(DEST/"coach_features.csv"))
    ids=keyed(coach)
    assert len(ids)==5527 and keyed(brackets)<=ids
    ranks=list(read_csv(DEST/"massey/consensus_features.csv"))
    assert keyed(ranks,("panel",))=={(y,tid,p) for y,tid in ids for p in ("available","balanced")}
    forbidden={"champion","rounds_won","actual_opponent","score_winner_in_ncaa","ncaa_result"}
    for table in (ap,pq,ref,brackets,coach,ranks):
        assert not (set(table[0]) & forbidden)
    for row in read_csv(DEST/"conference_event_reconciliation.csv"):
        if is_true(row["strict_admitted"]):
            assert is_true(cut[row["game_id"]]["strict_include"]) and int(row["margin"])>0
    return dict(legacy_games=len(replay),strict_games=counts["include"],scoring_valid=sum(r["replay_status"]=="valid" for r in replay),
                scoring_numeric_conflicts=len(conflicts),team_player_ap_and_rating_rows=len(ap),
                kaggle_bracket_entries=len(brackets),kaggle_coach_rows=len(coach),massey_panel_rows=len(ranks),
                prior_artifacts_hash_verified=protected_baseline())


def sources():
    output=[]
    def add(package,source,use,status):
        if source:
            output.append(dict(package=package,source=source,use=use,access_status=status))
    add("scoring","local:MacFax PostgreSQL Unix socket","Read-only season extracts and team box sums","verified")
    add("scoring","local:data/raw/macfax.dump","October 30 archive streamed locally without database target","verified")
    add("ratings","local:MacFax backend/backtesting/rating_replay.py","Pure in-memory algorithm only","verified")
    add("AP","https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/m_basketball_RB/D1.pdf","Previously verified independent AP fields and original local source notices","verified")
    add("AP","https://www.ncaa.org/terms-of-service/","Private noncommercial coursework with applicable source restrictions","reviewed")
    for package in ("crosswalk","brackets","coaches","conference","location","Massey"):
        add("Kaggle "+package,PAGE,"Authorized account-owner files kept private; no agent download or integration","files_verified")
    add("Kaggle terms",RULES,"2026 rules list CC BY 4.0, academic use and competition-specific data sharing restrictions","verified")
    add("Massey publication","https://www.kaggle.com/competitions/march-machine-learning-mania-2026/discussion/680419",
        "Publisher disclosure on delayed final-week rankings","verified")
    add("Massey conventions","https://www.kaggle.com/competitions/march-machine-learning-mania-2023/data",
        "Historical DayNum definition and approximation of release days","verified")
    evidence=paragraphs(REFERENCE/"cutoff_evidence.json")
    for r in evidence["broadcast"].values():
        add("Cutoff broadcast",r["source"],"Conservative national announcement broadcast threshold","verified")
    for r in evidence["finals"].values():
        add("Cutoff finals",r["source"],r["evidence_type"],"verified")
    for row in read_csv(RESULTS/"confirmed_noncompetitive_finals.csv"):
        add("Cutoff exceptions",row["source"],row["reason"],"verified")
    for row in read_csv(DEST/"conference_administrative_evidence.csv"):
        add("Conference exceptions",row["source"],"Verified no-contest advancement edge without a played game","verified")
    for y,league,kid,source in paragraphs(REFERENCE/"conference_event_adjudications.json")["bids"]:
        add("Conference bids",source,f"Independent {y} {league} automatic qualification","verified")
    for r in paragraphs(REFERENCE/"kaggle_coaching_history.json").values():
        add("Coach history",r["source"],"Pre-1985 dated Division I head-coaching appointment","verified")
    for y,source in paragraphs(REFERENCE/"bracket_documents.json").items():
        add("Announced brackets",source,f"Independently verified pre-play {y} topology","verified")
    for y,(source,note) in paragraphs(REFERENCE/"bracket_source_checks.json").items():
        add("Announced brackets",source,f"{y} {note}","candidate")
    return output


def main():
    verified=validate()
    write_csv(RESULTS/"expansion_source_provenance.csv",sources())
    raw_files=sorted(p for p in RAW.rglob("*") if p.is_file() and
                     not any(s.startswith(("draft_","reviewed_four_","initial_formula_")) for s in p.relative_to(RAW).parts)
                     and p.name!="derived_table_schemas.csv")
    schemas=[]
    for path in raw_files:
        if path.suffix!=".csv":
            continue
        with path.open(newline="",encoding="utf-8") as file:
            reader=csv.reader(file)
            fields=next(reader)
            n=sum(1 for _ in reader)
        schemas.append(dict(path=str(path.relative_to(RAW)),rows=n,columns="|".join(fields)))
    write_csv(RAW/"derived_table_schemas.csv",schemas)
    tracked=sorted(p for base in (SCRIPTS,TESTS,REFERENCE,RESULTS) for p in base.glob("*")
                   if p.is_file() and p.name!=NAME)
    keys=[*raw_files,RAW/"derived_table_schemas.csv",*tracked]
    write_json(RESULTS/NAME, dict(version="phase5_expansion_v1",date="2026-11-27",
        development=list(DEVELOPMENT),team_game_scope_sha256=digest(GAMES),modeling_dataset_sha256=digest(V3),
        previous_acquisition_manifest_sha256=digest(LEGACY),verified=verified,
        path_schema="data/raw/phase5_expansion_v1/derived_table_schemas.csv",
        canonical_artifacts=[describe(p) for p in keys],private_working_bytes_including_drafts=budget(),
        historical_results_use="1985–2019 prior NCAA rounds for the cohort-specific coaches only.",
        reserved_outcomes_used=False,no_championship_model_fitting=True,external_scoring_downloads=0))


if __name__=="__main__":
    main()
