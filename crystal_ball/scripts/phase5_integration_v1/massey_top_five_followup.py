"""Post-screen timing sensitivity for the fixed balanced top-five addition."""
from collections import defaultdict
from datetime import date
import json
import sys

import numpy as np
import pandas as pd

from evaluate import engine_class, outer, paired_outputs
from settings import CB, KEY, LEAD, OUT, RAW, RELEASE, YEARS, check_field, h, load, merge, output, read, read_labels

FOUR = "massey_bal_top_5_share"
SEVEN = "massey_bal7_top_5_share"
CODES = {"COL","DOL","MOR","POM","SAG","WLK"}
EXPANSION = CB/"scripts/phase5_expansion_v1"
sys.path.insert(0,str(EXPANSION))


def guarded_features(keys):
    m = load(EXPANSION/"massey_ordinals.py","phase5f_top_five_guard")
    m.RELEASE_GUARD_DAYS = 7
    meta = m.metadata()
    dates = read(RELEASE/"cutoff/eligibility.csv",["season","selection_date"]).drop_duplicates().set_index("season")
    active, linked = defaultdict(set), defaultdict(dict)
    for r in m.source_rows("MTeamConferences"):
        active[int(r["Season"])].add(r["TeamID"])
    for (y,tid),mid in m.crosswalk().items():
        linked[y][tid]=mid
    rows=[]
    for y,raw in m.date_groups():
        if y not in YEARS:
            continue
        day=(date.fromisoformat(dates.loc[y,"selection_date"])-m.day0(meta[y])).days
        _, data=m.review_year(y,raw,active[y],linked[y],day)
        by_team=defaultdict(list)
        for line in data:
            assert line["snapshot_day"]<=day-7
            by_team[line["team_id"]].append(line)
        linked_teams = set(linked[y].values())
        for row in keys[keys.season.eq(y)].itertuples(index=False):
            team=str(row.team_id)
            found=m.aggregate(by_team[team],CODES)
            assert team in linked_teams
            rows.append(dict(season=y,team_id=row.team_id,**{SEVEN:found["top_5_share"]},
                             systems=found["observed_systems"]))
    return merge(keys,pd.DataFrame(rows))


def main():
    pred=read(RAW/"development_predictors.csv")
    check_field(pred)
    inv=json.loads((OUT/"frozen_inventory.json").read_text())
    assert h(RAW/"development_predictors.csv")==inv["predictors_sha256"]
    extra=guarded_features(pred[KEY])
    output(RAW/"massey_top_five_followup.csv",extra)
    coverage=extra.groupby("season",as_index=False).agg(entrants=(SEVEN,"size"),observed=(SEVEN,"count"))
    output(OUT/"massey_top_five_followup_coverage.csv",coverage)
    data=merge(merge(pred,extra[KEY+[SEVEN]]),read_labels(pred[KEY])).copy()
    data["team"]=pred.team_id.astype(str)
    base=load(CB/"scripts/04_predictor_experiments.py","phase5f_top_five_fit")
    cols=inv["specs"][LEAD]["columns"]
    engine=engine_class(base)(data, cols+["ap_ranked",FOUR,SEVEN],"median")
    rows=[]
    names={LEAD: (None,LEAD), "balanced_top_five_four_day":(FOUR,LEAD),
           "balanced_top_five_seven_day":(SEVEN,"balanced_top_five_four_day")}
    for mode in ("loso","forward"):
        for training,held in outer(YEARS,mode,8):
            hold=data[data.season.eq(held[0])]
            for name,(feature,ref) in names.items():
                x=cols+[feature] if feature else cols
                _,logs,_,_=engine.eval(training,held,tuple(x),.3)
                p=np.exp(logs)
                assert len(p)==(65 if held[0]<=2010 else 68) and abs(float(p.sum())-1)<1e-12
                result=base.b.metrics(hold.reset_index(drop=True),p,logs).iloc[0].to_dict()
                result.pop("champion")
                rows.append(dict(model=name,category="post_screen_timing",window="full",validation=mode,reference=ref,**result))
    _,board=paired_outputs(pd.DataFrame(rows))
    fixed=read(OUT/"fixed_leaderboard.csv")
    original=fixed[fixed.model.eq(f"{LEAD}__{FOUR}")].sort_values("validation")
    replay=board[board.model.eq("balanced_top_five_four_day")].sort_values("validation")
    np.testing.assert_allclose(replay.log_loss,original.log_loss,rtol=0,atol=1e-10)
    output(OUT/"massey_top_five_followup.csv",board)


if __name__=="__main__":
    main()
