"""Replay the AP record-book rules against selected preseason and Week 6 cells."""
from collections import defaultdict
from datetime import date
import re
import subprocess

import numpy as np
import pandas as pd

from common14 import AUDIT, CB, DEV, HIST, KEY, OLD, js, normalized
from parse_preseason_ap import AP_PDF, completeness

RECORD_BOOK="https://s3.amazonaws.com/fs.ncaa.org/Docs/stats/m_basketball_RB/D1.pdf"
YEARLY_DATES={2022:("2021-10-18","2021-12-13"),2023:("2022-10-17","2022-12-12"),
              2024:("2023-10-16","2023-12-11"),2025:("2024-10-14","2024-12-09"),
              2026:("2025-10-13","2025-12-08")}
COLLEGE_ARCHIVE="https://www.collegepollarchive.com/basketball/men/first-poll-dates.cfm"
CELLS=re.compile(r"(?<!\S)(?:[tT]?\d{1,2}|-)(?!\S)")
TIES=re.compile(r"(?<!\S)(?:(?:[tT]-?)?\d{1,2}|-)(?!\S)")

class Names:
    def __init__(self,table):
        self.alias=js(CB/"data/phase5/reference/team_aliases.json")
        self.names=defaultdict(set)
        for r in table.itertuples():
            for name in (r.team,r.team_slug):
                self.names[r.season,normalized(name)].add(r.team_id)

    def resolve(self,year,name):
        k=normalized(name)
        if year==2024 and k=="flaatlantic":
            return next(iter(self.names[year,"floridaatlantic"]))
        mapped=self.alias.get(str(year),{}).get(k) or self.alias.get("all",{}).get(k)
        ids=self.names[year,normalized(mapped or name)]
        return next(iter(ids)) if len(ids)==1 else None

def edition(year):
    # The cached record book has consecutively numbered AP-only pages in this section.
    n=year-1852
    page=subprocess.check_output(["pdftotext","-f",str(n),"-l",str(n),"-layout",str(AP_PDF),"-"],text=True)
    assert page.splitlines()[0].strip()==f"{year-1}-{year%100:02d}" and "Week-by-Week AP Polls" in page
    lines=page.splitlines()
    h=next(i for i,v in enumerate(lines[:8]) if re.search(r"\bPS\b",v))
    ps=re.search(r"\bPS\b",lines[h])
    header=lines[h]
    next_line=False
    if not re.search(r"\d",header):
        header=lines[h+1]
        next_line=True
    dates=list(re.finditer(r"\d+",header))[:6]
    assert len(dates)==6
    columns=[ps,*dates]
    stop=(columns[5].end()+columns[6].end())//2
    result=[[],[]]
    for line in lines[h+1+next_line:]:
        first=line[:stop]
        parts=re.split(r"\s{2,}",first.strip(),maxsplit=1)
        if len(parts)!=2:
            continue
        name, vals=parts
        offset=line.index(vals,len(name))
        for token in (CELLS if year in DEV else TIES).finditer(line[offset:stop]):
            rank=token.group()
            if rank=="-":
                continue
            r=int(rank.lstrip("tT-"))
            col=min(range(len(columns)),key=lambda i:abs(offset+token.end()-columns[i].end()))
            if col in (0,5) and 1<=r<=25:
                result[col==5].append((name,r))
    return result,int(dates[4].group())

def reconstruct(table,entrant):
    names=Names(table)
    patch=js(OLD/"evidence/ap_evidence.json")
    entries=[]
    ledgers=[]
    issues=[]
    for y in entrant.season.unique():
        national=table[table.season.eq(y)].set_index("team_id")
        lists,day=edition(y)
        mapped={}
        for kind,raw in zip(("preseason","week6"),lists,strict=True):
            ranks={}
            bad=[]
            for name,rank in raw:
                who=names.resolve(y,name)
                if who is None or who in ranks:
                    bad.append(name)
                else:
                    ranks[who]=rank
            notes=patch.get(str(y),{}) if y in DEV else {}
            for name,rank in notes.get(kind+"_adjudications",{}).items():
                who=names.resolve(y,name)
                assert who is not None
                ranks[who]=rank
            complete=not bad and completeness(ranks.values())
            if y in HIST:
                predate,wdate=YEARLY_DATES[y]
                assert date.fromisoformat(wdate).day==day
            else:
                predate,wdate=(notes.get("preseason_date"),notes.get("week6_date"))
            cmp=pd.Series(ranks,dtype=float).reindex(national.index)
            old=national.ap_poll_week6
            different=int((~(old.eq(cmp)|(old.isna()&cmp.isna()))).sum()) if kind=="week6" else None
            ledgers.append(dict(season=y,edition=kind,raw_ranked_rows=len(raw),matched_ranked=len(ranks),complete=complete,
                                national_v3_disagreements=different,national_teams=len(national),
                                publication_date=predate if kind=="preseason" else wdate,
                                rank_source=RECORD_BOOK,date_source=COLLEGE_ARCHIVE if kind=="preseason" and y in HIST else RECORD_BOOK,
                                record_book_page=y-1852))
            for name in bad:
                issues.append(dict(season=y,edition=kind,source_name=name,reason="missing_or_ambiguous_team_identity"))
            mapped[kind]=(ranks,complete)
        for key in entrant.loc[entrant.season.eq(y),"team_id"]:
            pre,pre_complete=mapped["preseason"]
            w6,weekly_complete=mapped["week6"]
            act=w6.get(key)
            rank=act if act is not None else 26. if weekly_complete else np.nan
            prestate=1 if key in pre else 0 if pre_complete else np.nan
            seed=national.loc[key,"tournament_seed"]
            entries.append(dict(season=y,team_id=key,ap_poll_week6=rank,
                               ap_ranked=float(act is not None) if pd.notna(rank) else np.nan,
                               pre_unranked_top2=float(prestate==0 and seed<=2) if pd.notna(prestate) else np.nan))
    return pd.DataFrame(entries),pd.DataFrame(ledgers),pd.DataFrame(issues,columns=["season","edition","source_name","reason"])
