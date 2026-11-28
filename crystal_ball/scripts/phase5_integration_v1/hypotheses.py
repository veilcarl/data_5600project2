"""Count development-only groups with explicit unavailable and censored cases."""
import json

import numpy as np
import pandas as pd

from settings import KAGGLE, KEY, OUT, RAW, flag, h, output, read, write_json


def audit_openers(predictors):
    events=read(KAGGLE/"conference_event_reconciliation.csv",
                ["season","conference","day_num","winner_id","loser_id","game_id","strict_admitted","game_status"])
    events=events[~events.game_status.isin(["verified_administrative_event","date_after_forecast"])]
    pairs=[events.rename(columns={side:"team_id"})[KEY+["day_num","strict_admitted","game_id"]].assign(first_loss=lost)
           for side,lost in (("winner_id",0),("loser_id",1))]
    d=pd.concat(pairs,ignore_index=True).dropna(subset=["team_id"])
    d=d.sort_values(["season","team_id","day_num","game_id"])
    first=d.drop_duplicates(KEY,keep="first")
    counts=d.groupby(KEY+["day_num"]).size().rename("records_at_first_day").reset_index()
    first=first.merge(counts,on=KEY+["day_num"],validate="one_to_one")
    valid=first.records_at_first_day.eq(1)&flag(first.strict_admitted).eq(True)&first.game_id.notna()
    first["event_based_loss"]=first.first_loss.where(valid)
    checked=predictors[KEY+["conf_first_lost"]].merge(first[KEY+["event_based_loss"]],on=KEY,how="left",validate="one_to_one")
    np.testing.assert_allclose(checked.conf_first_lost,checked.event_based_loss,atol=0,rtol=0,equal_nan=True)
    return int(checked.conf_first_lost.notna().sum())


def main():
    frozen=json.loads((OUT/"frozen_inventory.json").read_text())
    train=RAW/"development_predictors.csv"
    assert h(train)==frozen["predictors_sha256"]
    t=read(train)
    matched=audit_openers(t)
    frame=t.merge(read(RAW/"evaluation_labels.csv"),on=KEY,validate="one_to_one")
    reasons=read(RAW/"entrant_availability.csv")
    tests={}
    def binary(name,col):
        tests[name]=(col,frame[col])
    def nonzero(name,col,observed_bound=False):
        val=frame[col]
        if observed_bound:
            lower=frame[col+"_lower"]
            val=val.combine_first(lower.where(lower.gt(0)))
        tests[name]=(col,val.gt(0).astype(float).where(val.notna()))
    def median(name,col):
        v=frame[col]
        target=v.groupby(frame.season).transform("median")
        tests[name]=(col,v.gt(target).astype(float).where(v.notna()))
    binary("Ten or more completed D1 head-coaching seasons","coach_years10")
    binary("First observed head-coaching season at this program","coach_first_program")
    binary("First observed D1 head-coaching season in data","coach_first_observed")
    binary("Independently verified first actual D1 head-coaching season","coach_first_actual")
    for c in ("appearances","wins","sweet_sixteen","elite_eight","final_fours","titles"):
        nonzero("At least one prior NCAA "+c.replace("_"," "),"coach_prev_"+c,True)
    binary("Lost the first played conference tournament game","conf_first_lost")
    binary("Won conference tournament","conf_title")
    nonzero("Advanced by at least one played conference tournament win","conf_advancement")
    nonzero("Positive conference tournament scoring margin","conf_margin")
    nonzero("Positive conference tournament adjusted margin","conf_margin_adjusted")
    nonzero("At least one verified administrative advance","conf_admin")
    binary("Conference did not stage a tournament","conf_no_tournament")
    v=frame.conf_rest
    tests["At least three local calendar days since last tournament game"]=("conf_rest",v.ge(3).astype(float).where(v.notna()))
    for name,col in [
      ("Qualified rotation PQ200","pq_rotation"),("Star PQ200","pq_star"),("Supporting cast PQ200","pq_cast"),
      ("Star-to-cast gap","pq_gap"),("Productive depth","pq_depth"),("Returning production share","pq_return"),
      ("Transfer production share","pq_transfer"),("Prior retained value share","pq_retained"),
      ("True nonstarter production","pq_bench"),("Balanced rank number","massey_bal_median"),
      ("Available rank number","massey_av_median"),("Balanced rank IQR","massey_bal_iqr"),
      ("Balanced early-to-late improvement","massey_bal_early_rank_improvement"),
      ("Balanced recent improvement","massey_bal_recent_rank_improvement_per_week"),
      ("Balanced rank instability","massey_bal_season_rank_sd")]:
        median(name+" above the season entrant median",col)
    counts,missing,continuous=[],[],[]
    inter=frame[KEY+["y","f4"]]
    for name,(field,value) in tests.items():
        for label,mask in (("yes",value.eq(1)),("no",value.eq(0)),("unavailable",value.isna())):
            g=frame[mask]
            counts.append(dict(hypothesis=name,feature=field,group=label,entrants=len(g),champions=int(g.y.sum()),final_four=int(g.f4.sum())))
        withheld=inter.loc[value.isna()].merge(reasons[reasons.feature.eq(field)][KEY+["status"]],on=KEY,how="left",validate="one_to_one")
        for reason,group in withheld.groupby("status",dropna=False):
            missing.append(dict(hypothesis=name,feature=field,reason=reason,entrants=len(group),
                champions=int(group.y.sum()),final_four=int(group.f4.sum())))
    for field in sorted({part[0] for part in tests.values()}):
        for name,mask in (("all",frame.season.notna()),("champions",frame.y.eq(1)),("final_four",frame.f4.eq(1))):
            observed=frame.loc[mask,field].dropna()
            continuous.append(dict(feature=field,population=name,available=len(observed),unavailable=int(mask.sum()-len(observed)),
              mean=observed.mean(),median=observed.median(),q25=observed.quantile(.25),q75=observed.quantile(.75)))
    out=pd.DataFrame(counts)
    totals=out.groupby("hypothesis")[["entrants","champions","final_four"]].sum()
    assert totals.entrants.eq(1070).all() and totals.champions.eq(16).all() and totals.final_four.eq(64).all()
    output(OUT/"historical_hypothesis_counts.csv",out)
    output(OUT/"historical_hypothesis_missingness.csv",pd.DataFrame(missing))
    output(OUT/"historical_hypothesis_distributions.csv",pd.DataFrame(continuous))
    write_json(OUT/"hypothesis_audit.json",dict(positive_censoring_rule="A positive lower bound can establish prior participation; a censored zero cannot establish none.",
                                               source_opener_parity_entrants=matched,hypotheses=len(tests),
                                               descriptive_only=True,hard_eliminations=False))


if __name__ == "__main__":
    main()
