"""Independently replay the published Phase 2, 5C and 5E predictions."""
import numpy as np
import pandas as pd

from settings import APFREE, CB, GRID, KEY, LEAD, OUT, RAW, RELEASE, V3, YEARS, audit_inputs, load, output, read, write_json


def selection(engine, train, mode, pool):
    records = []
    for label, cols in pool.items():
        complexity = len(cols) + ("ap_poll_week6" in cols)
        for C in GRID:
            records.append((engine.score(train, mode, cols, C), complexity, C, label))
    best = min(records)
    conservative = min((s for s in records if s[0] <= best[0] + .05),
                       key=lambda s: (s[1], s[2], s[0], s[3]))
    return best, conservative


def main():
    integrity = audit_inputs()
    diagnostic = load(CB/"scripts/05c_internal_diagnostics.py", "prior_diagnostics")
    p4, b = diagnostic.p4, diagnostic.b
    frame = b.field_data(b.source_data(V3), None)
    frame = frame.merge(read(CB/"results/phase5_diagnostics/diagnostic_features.csv"), on=KEY, validate="one_to_one")
    ap = read(RELEASE/"ap/independent_ap_predictors.csv", KEY+["week6_rank","week6_status","preseason_status"])
    frame = frame.merge(ap, on=KEY, validate="one_to_one")
    np.testing.assert_array_equal(frame.ap_poll_week6, frame.week6_rank.fillna(26.))
    np.testing.assert_array_equal(frame.ap_ranked, frame.week6_status.eq("ranked").astype(float))
    frame["ap_poll_week6"] = frame.week6_rank.fillna(26.)
    frame["ap_ranked"] = frame.week6_status.eq("ranked").astype(float)
    frame["pre_unranked_top2"] = (frame.preseason_status.eq("unranked") & frame.tournament_seed.le(2)).astype(float)
    specs, candidates, free = diagnostic.inventory()
    focus = ("P03","P05","P06","P03_raw_trap","P13_raw_recent","P15_raw_recent","P16_raw_recent",APFREE)
    pool = {name: specs[name][2] for name in candidates}
    added = sorted(({c for cols in pool.values() for c in cols} | {"pre_unranked_top2"}) - set(p4.E(frame).cols))
    e = p4.E(frame)
    e.cols += added
    e.num = np.column_stack([e.num, frame[added].to_numpy(float)])
    scores, coefficients = [], []
    for mode in ("loso","forward"):
        for train,test in e.splits(YEARS,mode):
            for name in focus:
                e.record(train,test,specs[name],.3,mode,scores,coefficients)
            e.record(train,test,(LEAD,"reference",specs["P03_raw_trap"][2]+("pre_unranked_top2",),"P03_raw_trap","full"),
                     .3,mode,scores,coefficients)
            t = frame[frame.season.isin(train)].reset_index(drop=True)
            v = frame[frame.season.isin(test)].reset_index(drop=True)
            c = b.tune(t,"ridge",b.RAW_BASE,list(GRID),mode)
            b12 = b.metrics(v,*b.normalize(v,b.fit_predict(t,v,"ridge",b.RAW_BASE,c),"sigmoid")).iloc[0].to_dict()
            scores.append(dict(**b12,validation=mode,model="B12_ridge",C=c))
            adjusted = [(e.score(train,mode,cols,c),len(cols)+("ap_poll_week6" in cols),c,name)
                        for name,cols in pool.items() for c in GRID]
            for tag,names in (("all",set(pool)),("apfree",set(free))):
                inner = [r for r in adjusted if r[3] in names]
                best = min(inner)
                conservative = min((r for r in inner if r[0]<=best[0]+.05),
                                   key=lambda r:(r[1],r[2],r[0],r[3]))
                for rule, (loss, _, penalty, name) in (("min",best),("conservative",conservative)):
                    sp=(f"N_{tag}_{rule}","nested",pool[name],name,"full")
                    e.record(train,test,sp,penalty,mode,scores,coefficients,loss,name)
            print("benchmark",mode,test[0],flush=True)
        e.eval.cache_clear()
        e.pre.cache_clear()
    df = pd.DataFrame(scores)
    archived = [read(CB/"results/phase5_diagnostics/season_scores.csv").query("model in @focus or model.str.startswith('N_')",engine="python"),
                read(CB/"results/phase2/season_scores.csv").query("model == 'B12_ridge'"),
                read(CB/"results/phase5_acquired_pilot/season_scores.csv").query("model == @LEAD and window == 'ap'")]
    targets = pd.concat([a[["validation","season","model","log_loss"]] for a in archived],ignore_index=True)
    joined = df.merge(targets.rename(columns={"log_loss":"reference_log_loss"}),on=["validation","season","model"],validate="one_to_one")
    assert len(joined)==len(targets)==len(df)
    joined["difference"] = joined.log_loss-joined.reference_log_loss
    tolerance = 1e-9
    worst = float(joined.difference.abs().max())
    output(RAW/"benchmark_season_scores.csv",joined)
    agg = joined.groupby(["model","validation"],as_index=False).agg(
        seasons=("season","size"),log_loss=("log_loss","mean"),reference_log_loss=("reference_log_loss","mean"),
        max_abs_discrepancy=("difference",lambda x:x.abs().max()),brier=("brier","mean"),
        top1=("top1","sum"),top5=("top5","sum"),top10=("top10","sum"),mean_rank=("rank","mean"))
    output(OUT/"benchmark_reproduction.csv",agg)
    write_json(OUT/"benchmark_validation.json",dict(**integrity,tolerance=tolerance,maximum_discrepancy=worst,
               compared_outer_seasons=len(joined),pass_within_tolerance=worst<tolerance,
               week6_processing="Independent reconstruction, bit-for-bit rank and ranked status equality to the prior input."))
    assert worst<tolerance, worst


if __name__ == "__main__":
    main()
