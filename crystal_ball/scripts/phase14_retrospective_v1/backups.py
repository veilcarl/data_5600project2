"""Read only the needed fields of local database archives. No database is restored."""
from collections import Counter
from datetime import datetime
import json
import re
import subprocess

import pandas as pd
from common_retro import AUDIT, DATE, EVIDENCE, KEY, MACFAX, ROOT, flag, metadata_sql, output, publish, sha, verify_original, write_json

ARCHIVE={
    "oct30":ROOT/"data/raw/macfax.dump",
    "nov19":MACFAX/"backups/macfax_20261119_191015_pre_2027_pbp.dump",
    "nov21":MACFAX/"backups/macfax_20261121_152551_pre_deploy_catchup.dump",
}
RATINGS=("team_id","season_id","computed_at","is_pre_tournament","adj_em","adj_tempo","hca_estimate","wab",
         "sos_rank","adj_drb_pct","adj_orb_pct","adj_opp_tov_pct","games_played")
GAME_META=("id","season_year","game_date","start_time_utc","source","source_game_id","home_team_id","away_team_id",
           "created_at","updated_at","status","raw_json")

def unpack(line, positions, fields):
    parts=line.split(b"\t")
    return {f:None if parts[positions[f]]==b"\\N" else parts[positions[f]].decode("utf-8")
            for f in fields if f in positions}

def rows(path,table,fields,eligibility):
    p=subprocess.Popen(["pg_restore","--data-only","-t",table,"-f","-",str(path)],stdout=subprocess.PIPE)
    layout=None
    try:
        for line in p.stdout:
            if line.startswith(b"COPY public."+table.encode()+b" "):
                header=line.decode().split("(")[1].split(")")[0].replace('"','')
                layout={field:i for i,field in enumerate(header.split(", "))}
                continue
            if layout is None:
                continue
            buf=line.rstrip(b"\n")
            if buf==b"\\.":
                break
            if eligibility(buf,layout):
                yield unpack(buf,layout,fields)
        for _ in p.stdout:
            pass
    finally:
        p.stdout.close()
        if p.wait()!=0:
            raise RuntimeError(f"Failed to read {path.name} {table}")

def timestamp_nodes(payload):
    if not payload:
        return {}
    # Only these two known shapes are of interest. No play-by-play/results are output.
    try:
        obj=json.loads(payload.replace("\\\\","\\"))
    except ValueError:
        return {"metadata_parseable":False}
    header=obj.get("header",{})
    event=(header.get("competitions") or obj.get("competitions") or [{}])[0]
    result={}
    for tag,record in (("root",obj),("header",header),("competition",event)):
        if not isinstance(record,dict):
            continue
        for k in ("date","startDate","endDate","endTime","finalTime","completedAt","lastModified"):
            v=record.get(k)
            if isinstance(v,str) and len(v)<=70:
                result[tag+"_"+k]=v
        st=record.get("status")
        if isinstance(st,dict):
            t=st.get("type")
            if isinstance(t,dict):
                for k in ("name","state","completed","detail"):
                    v=t.get(k)
                    if isinstance(v,(str,bool)):
                        result[tag+"_status_"+k]=v
    return result

def main():
    verify_original()
    candidates=pd.read_csv(AUDIT/"cutoff_metadata_review.csv",dtype={"game_id":str})
    ids=set(candidates.game_id)
    rset=[]
    sources=[]
    metadata=[]
    for tag,path in ARCHIVE.items():
        toc=subprocess.check_output(["pg_restore","-l",str(path)],text=True)
        def archive_season(buf,pos):
            return int(unpack(buf,pos,("year",))["year"]) in DATE
        years={r["id"]:int(r["year"]) for r in rows(path,"core_season",("id","year","selection_sunday_date"),archive_season)}
        def eligible_rating(buf,pos):
            m=unpack(buf,pos,("season_id","is_pre_tournament"))
            return m.get("is_pre_tournament")=="t" and m.get("season_id") in years
        rates=[dict(season=years[r["season_id"]],snapshot=tag,**r)
               for r in rows(path,"core_teamseasonratings",RATINGS,eligible_rating)]
        rset.extend(rates)
        def eligible_game(buf,pos):
            vals=unpack(buf,pos,("id","season_year","game_date"))
            return (vals["id"] in ids and vals.get("season_year") in set(map(str,DATE))
                    and vals["game_date"]<=DATE[int(vals["season_year"])])
        if tag in ("oct30","nov21"):
            for rec in rows(path,"core_game",GAME_META,eligible_game):
                more=timestamp_nodes(rec.pop("raw_json",None))
                metadata.append(dict(snapshot=tag,**rec,**more))
        sources.append(dict(snapshot=tag,path=path.name,sha256=sha(path),bytes=path.stat().st_size,
                             chronology=next(s.strip("; ") for s in toc.splitlines() if "Archive created at" in s),
                             predictor_rows=len(rates)))
    output(EVIDENCE/"archived_pregame_ratings.csv",pd.DataFrame(rset))
    output(EVIDENCE/"archived_target_game_metadata.csv",pd.DataFrame(metadata))
    # Reuse the verified prior read-only SQL. Recheck the current local source for intervening changes.
    script=ROOT/"crystal_ball/scripts/phase14_historical_v1/ratings.sql"
    now=EVIDENCE/"current_ratings.csv"
    if not now.exists():
        publish(now,metadata_sql(script))
    write_json(EVIDENCE/"archive_manifest.json",dict(archives=sources,local_only=True,
                   current_sql_sha256=sha(script),current_sha256=sha(now),
                   method="pg_restore -f - streams selected tables to an explicit field projection; filters historical regular-date game IDs and pre-tournament rating rows before decoding numerical fields. No restore, raw payload export or finish fields used."))

if __name__=="__main__":
    main()
