"""Reconstruct Phase 14B candidates and audit sources without publishing incomplete intake."""
import io

import numpy as np
import pandas as pd

from common14 import AUDIT, CB, CORE, DEV, EXP, HIST, KEY, OLD, RAW, ROOT, YEARS, V3, V3_FIELDS, anchored, flag, hashes, joined, js, output, read_projected, sha, v3, write_json
from polls import AP_PDF, reconstruct as ap_reconstruct
from players import IDS, MAP, add_duration, derive, load_previous, prep_dev
from scores import GAME_FIELDS, game_form, inventory, static

CHECKPOINT=RAW/"phase5_integration_v1/development_predictors.csv"
D1_GAMES=RAW/"phase5_team_games.csv"
LEGACY_BASE=ROOT/"data/interim/base.csv"
LEGACY_BOX=ROOT/"data/raw/team_games_rows.csv"
REASON_EMPTY={"raw_under10":"legacy_box_coverage_failed","game_recent10_change":"legacy_box_coverage_failed",
              "ap_poll_week6":"unavailable_or_incomplete_week6","ap_ranked":"unavailable_or_incomplete_week6",
              "pre_unranked_top2":"unavailable_or_incomplete_preseason"}
GAME_METRICS=("raw_under10","game_recent10_change")
DISCRETE={"games_played","sos_rank","tournament_seed","inside_trapezoid","ap_poll_week6","ap_ranked","pre_unranked_top2"}


def bits_equal(a,b):
    return a.eq(b)|(a.isna()&b.isna())


def numeric_equal(a,b):
    return np.isclose(a,b,rtol=1e-8,atol=1e-8,equal_nan=True)


def ratings_reconciliation(table,db):
    # The committed interim export includes label columns. Only its explicit forecast fields are projected.
    old=read_projected(LEGACY_BASE,[f for f in V3_FIELDS if f!="wab_z"]+["tournament_region"],{"team_id":str})
    dt=table[table.season.isin(HIST)].copy()
    ent=inventory(table,HIST).assign(entrant=True)
    dt=joined(dt,ent)
    dt["entrant"]=dt.entrant.eq(True)
    live=joined(dt,db)
    archived=joined(dt,old)
    cols=list(set(CORE)-{"wab_z"}|{"adj_tempo","wab","ap_poll_week6"})
    rows=[]
    for f in sorted(cols):
        # The v3 exporter persists six decimals. Reconcile the archived projection at its recorded precision.
        original=archived[f+"_y"].round(6)
        left=archived[f+"_x"]
        file_agrees=numeric_equal(left,original)
        online_left=live[f+"_x"]
        online_right=live[f+"_y"].round(6)
        db_agrees=numeric_equal(online_left,online_right)
        for y in HIST:
            mask=dt.season.eq(y)
            target=mask&dt.entrant
            rows.append(dict(season=y,feature=f,national=mask.sum(),entrants=target.sum(),
                 frozen_base_disagreements=int((~file_agrees&mask).sum()),frozen_base_entrant_disagreements=int((~file_agrees&target).sum()),
                 live_vs_frozen_disagreements=int((~db_agrees&mask).sum()),live_vs_frozen_entrant_disagreements=int((~db_agrees&target).sum()),
                 live_abs_max_difference=(online_left[mask]-online_right[mask]).abs().max()))
    meta=joined(ent,db[KEY+["computed_at","selection_sunday_date"]])
    ts=pd.to_datetime(meta.computed_at,utc=True,format="mixed")
    meta["before_or_on_selection_date"]=ts.dt.strftime("%Y-%m-%d").le(meta.selection_sunday_date)
    provenance=meta.groupby("season",as_index=False).agg(entrants=("team_id","size"),
        first_live_computed_utc=("computed_at","min"),last_live_computed_utc=("computed_at","max"),
        matched_asof_timestamp=("before_or_on_selection_date","sum"),
        selection_sunday_date=("selection_sunday_date","first"))
    return pd.DataFrame(rows),provenance


def audit_game_archive(g):
    # Metadata first, then parse scores only in date-eligible archived rows.
    header=LEGACY_BOX.open().readline()
    dates=g.groupby("season").selection_sunday_date.first().to_dict()
    source=[]
    with LEGACY_BOX.open() as f:
        next(f)
        for line in f:
            # First three fields are season, game_id, game_date, with simple numeric prefix.
            fields=line.split(",",3)
            y=int(fields[0])
            if y in dates and fields[2]<=dates[y]:
                source.append(line)
    old=pd.read_csv(io.StringIO(header+"".join(source)),dtype=IDS,usecols=[
        "season","game_id","team_id","opp_id","game_date","pts","opp_pts","fga","opp_fga","periods"])
    target=g.merge(old,on=["season","game_id","team_id"],how="outer",validate="one_to_one",
                   suffixes=("","_old"),indicator=True)
    fields=["opp_id","game_date","pts","opp_pts","fga","opp_fga"]
    identity=[f for f in fields if f not in ("fga","opp_fga")]
    matches=target._merge.eq("both")
    for col in identity:
        matches &= bits_equal(target[col],target[col+"_old"])
    target["identity_matched"]=matches
    target["box_fga_matched"]=matches&bits_equal(target.fga,target.fga_old)&bits_equal(target.opp_fga,target.opp_fga_old)
    target["period_matched"]=matches&bits_equal(target.period_count,target.periods)
    target["live_sides"]=target._merge.ne("right_only")
    target["legacy_sides"]=target._merge.ne("left_only")
    return target.groupby("season",as_index=False).agg(live_sides=("live_sides","sum"), legacy_sides=("legacy_sides","sum"),
        exact_identity_scores=("identity_matched","sum"),matched_fga_both_sides=("box_fga_matched","sum"),
        matched_periods=("period_matched","sum"))


def frozen_residuals(g, table):
    draw=g.copy()
    ratings=table[KEY+["adj_em"]]
    for side,name in (("team_id","team_adj_em"),("opp_id","opp_adj_em")):
        draw=draw.drop(columns=name).merge(ratings.rename(columns={"team_id":side,"adj_em":name}),
                                         on=["season",side],how="left",validate="many_to_one")
    return game_form(draw,ratings)


def cutoff_masks(g):
    # The Phase 5 strict policy keeps stored-date pre-cutoff finals and needs affirmative evidence on the cutoff date.
    # Exclude possible administrative-zero finals from the strict lane pending positive competitive evidence.
    previous=g.game_date.lt(g.selection_sunday_date)
    potential_admin=g.pts.eq(0)|g.opp_pts.eq(0)
    strict=previous&~potential_admin
    day=g.game_date.eq(g.selection_sunday_date)
    home=g[flag(g.is_home)].copy()
    audit=home.assign(before_date=previous.loc[home.index],same_day=day.loc[home.index],
                      possible_administrative=potential_admin.loc[home.index],strict_included=strict.loc[home.index])
    summary=audit.groupby("season",as_index=False).agg(legacy_game_count=("game_id","size"),
        strictly_included=("strict_included","sum"),same_day_unproven=("same_day","sum"),
        possible_administrative_zero=("possible_administrative","sum"))
    return strict,summary


def future_boxes(games,players,year):
    g=games[games.season.eq(year)]
    team=g[g.fga.notna()][["game_id","team_id","game_date","opponent_id","team_box_pts","fgm","fga","fg3m","fg3a","ftm","fta"]]
    return players[players.season.eq(year)].copy(),team.rename(columns={"team_box_pts":"pts"})


def replay(source, expected, columns):
    check=source.merge(expected,on=KEY,validate="one_to_one",suffixes=("","_pinned"))
    assert len(check)==1070
    rows=[]
    for year,d in check.groupby("season",sort=True):
        for col in columns:
            a,b=d[col],d[col+"_pinned"]
            miss=a.isna().ne(b.isna())
            value=bits_equal(a,b) if col in DISCRETE else numeric_equal(a,b)
            difference=(a-b).abs()
            rows.append(dict(season=year,feature=col,entrants=len(d),reconstructed_available=a.count(),pinned_available=b.count(),
                             null_mask_mismatches=int(miss.sum()),value_mismatches=int((~value&~miss).sum()),
                             max_abs_difference=difference.max()))
    return pd.DataFrame(rows)


def coverage(frame, columns, helper):
    result=[]
    for (y,c), part in (( (y,c), g) for y,g in frame.groupby("season") for c in columns):
        miss=part[c].isna()
        joined_=part[KEY].merge(helper,on=KEY,how="left",validate="one_to_one")
        general=flag(joined_.general_dual_90)
        prior=flag(joined_.prior_national_dual_90)
        why=np.full(len(part),REASON_EMPTY.get(c,"source_value_unavailable"),dtype=object)
        if c=="pq_retained":
            why=np.select([joined_.continuity_status.eq("unknown_origin_above_10pct"),
                 joined_.continuity_status.eq("zero_above_baseline_value"),~general,~prior],
                 ["historical_origin_unverified","structural_zero_value_denominator","general_90_gate_failed","prior_coverage_gate_failed"],
                 default="prior_program_coverage_or_identity_unverified")
        elif c in MAP:
            normal="rotation_metric_unavailable" if c=="pq_rotation" else "structural_or_rotation_metric_unavailable"
            why=np.where(general,normal,"general_90_gate_failed")
        counts=pd.Series(why[miss.to_numpy()],dtype=str).value_counts()
        result.append(dict(season=y,feature=c,entrants=len(part),available=int((~miss).sum()),missing=int(miss.sum()),
                           missing_reasons="|".join(f"{k}={v}" for k,v in counts.items())))
    return pd.DataFrame(result)


def main():
    contract,pins=anchored()
    fields=contract["predictor_columns"]
    allteams=v3()
    stat=static(allteams,YEARS)
    ap,poll_ledger,issues=ap_reconstruct(allteams,stat[KEY])
    output(AUDIT/"ap_poll_validation.csv",poll_ledger)
    output(AUDIT/"ap_identity_issues.csv",issues)
    dev_games=read_projected(D1_GAMES,GAME_FIELDS,IDS)
    dev_form=game_form(dev_games,allteams)
    cov=read_projected(CHECKPOINT,KEY+fields,{"team_id":str})
    games=pd.read_csv(AUDIT/"captures/games.csv.gz",dtype=IDS,low_memory=False)
    players=pd.read_csv(AUDIT/"captures/players.csv.gz",dtype=IDS,low_memory=False)
    ratings=pd.read_csv(AUDIT/"captures/ratings.csv.gz",dtype=IDS,low_memory=False)
    diff,chronology=ratings_reconciliation(allteams,ratings)
    output(AUDIT/"rating_snapshot_drift.csv",diff)
    output(AUDIT/"rating_snapshot_timing.csv",chronology)
    output(AUDIT/"legacy_game_reconciliation.csv",audit_game_archive(games))
    strict,timing=cutoff_masks(games)
    output(AUDIT/"game_cutoff_summary.csv",timing)
    history_form=frozen_residuals(games,allteams)
    strict_form=frozen_residuals(games[strict],allteams)
    together=history_form.merge(strict_form,on=KEY,suffixes=("_legacy","_strict"),validate="one_to_one")
    scopes=pd.concat([prep_dev(dev_games),add_duration(games[strict])],ignore_index=True)
    def load_for(year):
        return load_previous(year) if year<=2021 else future_boxes(games,players,year)
    pq,quality=derive(scopes,load_for)
    output(AUDIT/"national_pq200_coverage.csv",quality)
    entrants=stat[KEY].merge(together,on=KEY,how="inner",validate="one_to_one")
    rec=[]
    for y,g in entrants.groupby("season"):
        for f in GAME_METRICS:
            a,b=g[f+"_legacy"],g[f+"_strict"]
            rec.append(dict(season=y,feature=f,legacy_available=a.count(),strict_available=b.count(),
                            values_differ=int((~bits_equal(a,b)).sum()),max_abs_difference=(a-b).abs().max()))
    output(AUDIT/"strict_game_form_sensitivity.csv",pd.DataFrame(rec))
    replay_table=joined(joined(joined(stat[stat.season.isin(DEV)],ap),dev_form),pq)[KEY+fields]
    audit=replay(replay_table,cov,fields)
    output(AUDIT/"development_definition_replay.csv",audit)
    history=joined(joined(joined(stat[stat.season.isin(HIST)],ap),history_form),pq)[KEY+fields]
    assert history.groupby("season").size().eq(68).all() and len(history)==340
    output(AUDIT/"historical_feature_coverage.csv",coverage(history,fields,pq))
    # Candidates stay in audit/. Publication depends on source truth and announced topology, checked separately.
    output(AUDIT/"unreleased_predictor_candidates.csv",history)
    source_paths=[V3,LEGACY_BASE,LEGACY_BOX,CHECKPOINT,D1_GAMES,AP_PDF,EXP/"cutoff/eligibility.csv"]
    source_paths += [OLD/f"macfax/player_boxes/{y}.csv.gz" for y in (*DEV,2020)]
    source_paths += [EXP/f"team_boxes/{y}.csv.gz" for y in (*DEV,2020)]
    # The legacy project files are one level above crystal_ball.
    sources={str(p.relative_to(ROOT)):sha(p) for p in source_paths}
    contract_after,pins_after=anchored()
    assert pins==pins_after and contract_after==contract
    write_json(AUDIT/"predictor_audit.json",dict(frozen_pins=pins,source_sha256=sources,historical_entrants=len(history),
        reconstructed_static_features=len(fields),development_entrants=1070,compared_cells=int(audit.entrants.sum()),
        development_null_mask_mismatches=int(audit.null_mask_mismatches.sum()),
        development_value_mismatches=int(audit.value_mismatches.sum()),no_reserved_outcomes=True,
        player_prior_scope="Exact Phase 5 annual strict Selection Sunday scopes, not complete post-tournament seasons.",
        certification="Source reconstruction, validation and limitation audit only. No Phase 14B model intake is released here."))

if __name__=="__main__":
    main()
