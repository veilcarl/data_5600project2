"""Verify Phase 6 completeness, boundaries and reproducible checksums."""
import subprocess

from phase6 import CB, GRID, HERE, KEY, OUT, P5_PREDICTORS, PRIVATE, ROOT, SOURCE, YEARS, check_field, h, js, read, verify_inputs, write_json

MANIFEST=OUT/"verification_manifest.json"
REPORT=CB/"reports/phase6_bracket_v1.md"
SHARE=CB/"reports/phase6_bracket_v1_shareable.md"


def is_ignored(path):
    rel=str(path.relative_to(ROOT))
    git=subprocess.run(["git","--no-optional-locks","check-ignore","--quiet","--",rel],cwd=ROOT,check=False)
    assert git.returncode in (0,1)
    return git.returncode==0


def main():
    pin=verify_inputs()
    frozen=js(OUT/"frozen_inventory.json")
    evaluation=js(OUT/"evaluation_manifest.json")
    reference=js(OUT/"reference_validation.json")
    topology=read(OUT/"topology_validation.csv")
    independently=read(OUT/"independent_topology_parity.csv")
    den=read(PRIVATE/"championship_probability_checks.csv")
    predictor=read(PRIVATE/"fixed_path_predictors.csv")
    audit=read(PRIVATE/"fold_pairwise_fit_scopes.csv")
    check_field(predictor)
    assert predictor[KEY].equals(read(P5_PREDICTORS,KEY))
    assert h(PRIVATE/"fixed_path_predictors.csv")==frozen["path_sha256"]
    assert h(OUT/"frozen_inventory.json")==evaluation["inventory_sha256"]
    assert h(HERE/"inventory.py")==frozen["inventory_source_sha256"]
    assert frozen["ridge_grid"]==list(GRID)
    assert reference["maximum_discrepancy"]==0. and reference["comparisons"]==192
    assert evaluation["reserved_outcome_rows_parsed"]==0 and evaluation["competitive_games"]==1053
    assert topology.season.tolist()==list(YEARS) and topology.entrants.sum()==1070 and topology.slots.sum()==1054
    assert len(independently)==10 and independently.seed_region_round_and_site_parity.all()
    assert len(den)==evaluation["candidate_comparisons"] and den.season.isin(YEARS).all()
    assert den.entrants.eq(den.season.le(2010).map({True:65,False:68})).all() and den.abs_error.max()<1e-12
    for r in audit.fillna({"train_years":""}).itertuples():
        train={int(t) for t in r.train_years.split("|") if t}
        assert train<=set(YEARS) and r.season not in train
        assert r.validation!="forward" or all(t<r.season for t in train)
    assert read(OUT/"simulation_validation.csv").passed.all()
    coverage=read(OUT/"entrant_coverage.csv")
    assert coverage.groupby("feature").field.sum().eq(1070).all()
    assert set(predictor)-set(KEY)==set(coverage.feature)
    assert set(predictor).isdisjoint({"winner","loser","y","champion","f4"})
    groups={
       "private":sorted(PRIVATE.glob("*.csv")),
       "research_results":sorted(p for p in OUT.rglob("*") if p.is_file() and p not in (MANIFEST,OUT/".gitignore")),
       "scripts_and_tests":sorted(HERE.glob("*.py")),
       "reports":[REPORT,SHARE],
       "ignore_rules":[OUT/".gitignore",CB/"reports/.gitignore"],
    }
    for p in [*groups["private"],*groups["research_results"],REPORT,SOURCE/"MNCAATourneyCompactResults.csv",PRIVATE/"mpl_cache"]:
        assert is_ignored(p),p
    assert not is_ignored(SHARE)
    records={k:[dict(path=str(p.relative_to(CB)),bytes=p.stat().st_size,sha256=h(p)) for p in paths]
             for k,paths in groups.items()}
    write_json(MANIFEST,dict(inputs=pin,additional_announced_sources=js(OUT/"announced_input_manifest.json"),audit=evaluation,
        scope="Development-only Phase 6, exact in-memory local simulation, no NCAA placement or venue model.",
        stated_limits=["Tournament pairwise estimates use Selection Sunday, with fixed chronological fallback before two prior tournaments.",
                       "The ten independently corroborated editions were refit separately.",
                       "Seven-day rank panels exclude 2021 only in a matched sensitivity.",
                       "Shared report uses MacFax-only strength comparisons without licensed bracket or ranking data."],
        candidate_inventory_sha256=h(OUT/"frozen_inventory.json"),git_ignored_private_and_local_results=True,
        bytes_by_group={k:sum(r["bytes"] for r in rows) for k,rows in records.items()},artifacts=records))


if __name__=="__main__":
    main()
