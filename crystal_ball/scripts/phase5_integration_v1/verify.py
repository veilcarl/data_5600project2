"""Check the Phase 5F release and record hashes for its reproducible outputs."""
import json
import subprocess

from settings import CB, HERE, KEY, OUT, RAW, ROOT, YEARS, audit_inputs, check_field, h, read, write_json

MANIFEST = OUT/"phase5f_manifest.json"
REPORTS = [CB/"reports/phase5_integration_v1.md", CB/"reports/phase5_integration_v1_shareable.md"]
MEASURED = {
    "benchmarks": {"wall_seconds":18.93,"peak_rss_KiB":399348},
    "snapshots": {"wall_seconds":8.60,"peak_rss_KiB":189864},
    "supplements": {"wall_seconds":51.14,"peak_rss_KiB":271256},
    "integrate": {"wall_seconds":1.43},
    "evaluate": {"wall_seconds":29.32,"peak_rss_KiB":451520},
    "plots": {"wall_seconds":2.22,"peak_rss_KiB":189496},
    "massey_top_five_followup": {"wall_seconds":9.36,"peak_rss_KiB":266160},
}


def is_ignored(path):
    rel = str(path.relative_to(ROOT))
    result = subprocess.run(["git","--no-optional-locks","check-ignore","--quiet","--",rel],cwd=ROOT,check=False)
    assert result.returncode==0,rel


def main():
    provenance=audit_inputs()
    inventory=json.loads((OUT/"frozen_inventory.json").read_text())
    evaluation=json.loads((OUT/"evaluation_manifest.json").read_text())
    predictors=RAW/"development_predictors.csv"
    pred=read(predictors)
    check_field(pred)
    assert len(pred.columns)==167 and not set(pred)&{"champion","made_f4","y","f4"}
    assert h(predictors)==inventory["predictors_sha256"]
    assert h(OUT/"frozen_inventory.json")==evaluation["inventory_sha256"]
    assert not evaluation["reserved_outcomes_used"]
    den=read(RAW/"probability_denominator_checks.csv")
    assert den.season.isin(YEARS).all()
    assert den.entrants.eq(den.season.le(2010).map({True:65,False:68})).all()
    assert den.probability_sum_error.max()<1e-12
    labels=read(RAW/"evaluation_labels.csv")
    assert labels[KEY].equals(pred[KEY])
    for path in [*RAW.rglob("*.csv"), RAW/"mpl_cache",
                 CB/"data/raw/phase5/kaggle/2026/MTeams.csv"]:
        is_ignored(path)
    timing=read(OUT/"massey_top_five_followup_coverage.csv")
    assert timing.season.tolist()==list(YEARS) and timing.entrants.sum()==1070
    assert timing.observed.sum()==1002 and timing.loc[timing.season.eq(2021),"observed"].item()==0
    assert "balanced_top_five_seven_day" not in inventory["specs"]
    choices=read(OUT/"nested_fold_choices.csv")
    forward=choices[choices.validation.eq("forward")]
    assert forward.latest_inner_test_season.lt(forward.season).all()
    assert (choices.loc[choices.rule.eq("conservative"),"inner_log_loss"]
            .sub(choices.loc[choices.rule.eq("conservative"),"inner_minimum"]).le(.0500000001).all())
    artifacts={}
    groups=(("private", sorted(RAW.glob("*.csv"))),("aggregate",sorted(p for p in OUT.rglob("*") if p.is_file() and p!=MANIFEST)),
            ("research_source", sorted(HERE.glob("*.py"))),
            ("validation_source", sorted((CB/"tests/phase5_integration_v1").glob("*.py"))),("reports",REPORTS))
    for group, paths in groups:
        artifacts[group]=[dict(path=str(p.relative_to(CB)),bytes=p.stat().st_size,sha256=h(p)) for p in paths]
    write_json(MANIFEST,dict(
        **provenance,rows=len(pred),predictor_count=len(pred.columns)-2,minimum_outer_field=int(den.entrants.min()),
        maximum_outer_field=int(den.entrants.max()),verified_probability_fields=len(den),
        reserved_outcomes_used=False,private_material_git_ignored=True,frozen_candidate_sha256=h(OUT/"frozen_inventory.json"),
        bytes_by_group={group:sum(row["bytes"] for row in rows) for group,rows in artifacts.items()},
        recorded_execution_measurements=MEASURED,artifacts=artifacts))


if __name__=="__main__":
    main()
