"""Adjudicate targeted regular-season cutoff dates and administrative scores."""
from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from common_retro import AUDIT, DATE, EVIDENCE, HIST, flag, output, sha, write_json
from common14 import EXP, KAGGLE

NEC="https://necsports.com/schedule.aspx?schedule=9324"
SHU="https://sacredheartpioneers.com/sports/mens-basketball/schedule/2021-22"
WAGNER="https://wagnerathletics.com/sports/mens-basketball/schedule/2021-22?grid=true"
SWAC="https://pvpanthers.com/news/2022/1/2/mens-basketball-continues-to-be-on-pause-due-to-covid-19-protocols.aspx?path=asmt"
SU="https://gojagsports.com/news/2022/1/4/mens-basketball-su-mens-basketball-game-vs-prairie-view-am-canceled.aspx"
NMS22="https://nmstatesports.com/news/2022/1/7/mens-basketball-south-texas-showdown-on-tap-as-nm-state-tangles-with-utrgv.aspx"
GCU="https://gculopes.com/news/2022/1/7/mens-basketball-lopes-game-at-lamar-canceled"
WAC23="https://www.nbcsports.com/college-basketball/news/wac-deems-new-mexico-states-remaining-games-as-forfeits"
NMS23="https://president.nmsu.edu/correspondence/021123%20Basketball%20Update.pdf"
CBU="https://wacsports.com/schedule.aspx?schedule=3282"
ADMIN={
    "401370817":("2022-01-06",SHU,"NEC conference forfeit against Central Connecticut"),
    "401370829":("2022-01-06",NEC,"NEC conference forfeit against Merrimack"),
    "401370830":("2022-01-08",NEC,"NEC conference forfeit against Bryant"),
    "401370856":("2021-12-29",NEC,"NEC conference forfeit at Mount St. Mary's"),
    "401370857":("2021-12-31",WAGNER,"NEC conference forfeit at Mount St. Mary's"),
    "401370893":("2022-01-08",WAGNER,"NEC conference forfeit against Sacred Heart"),
    "401373159":("2022-01-03",SWAC,"SWAC nonplayed game during Prairie View pause"),
    "401373175":("2022-01-05",SU,"SWAC canceled game during Prairie View pause"),
    "401402244":("2022-01-06",NMS22,"WAC COVID cancellation and conference-only forfeit"),
    "401371464":("2022-01-08",GCU,"WAC COVID cancellation; matchup unplayed"),
    "401527877":("2023-02-11",CBU,"WAC 2–0 entry during NM State shutdown"),
    "401481134":("2023-02-15",WAC23,"WAC administrative forfeit of remaining NM State schedule"),
    "401481140":("2023-02-18",WAC23,"WAC administrative forfeit of remaining NM State schedule"),
    "401481143":("2023-02-22",WAC23,"WAC administrative forfeit of remaining NM State schedule"),
    "401481159":("2023-03-01",WAC23,"WAC administrative forfeit of remaining NM State schedule"),
    "401481165":("2023-03-03",WAC23,"WAC administrative forfeit of remaining NM State schedule"),
}
BROADCAST={
    2022:"https://www.cbssports.com/college-basketball/news/2022-ncaa-tournament-bracket-expert-picks-no-1-seeds-predicted-before-selection-sunday-show/",
    2023:"https://www.cbssports.com/college-basketball/news/2023-selection-sunday-show-march-madness-bracket-revealed-for-ncaa-tournament-time-watch-live-stream-online/",
    2024:"https://www.inquirer.com/college-sports/ncaa-selection-sunday-bracket-tournament-start-time-channel-stream-schedule-20240317.html",
    2025:"https://www.cbssports.com/college-basketball/news/2025-selection-show-march-madness-bracket-revealed-ncaa-tournament-time-where-to-watch-live-stream-online/",
    2026:"https://www.cbssports.com/college-basketball/news/selection-sunday-2026-march-madness-bracket-reveal-show/",
}
BOOK={"6593954":("https://mgoblue.com/documents/download/2026/3/15/20260315-bkm-purdue.PDF",
                 "14:30 America/Chicago, game duration 1:59, nominal finish 17:29 Eastern. Source does not identify exact wall-clock tip or time of public delivery.")}
BASE=KAGGLE/"MRegularSeasonCompactResults.csv"
SEASONS=KAGGLE/"MSeasons.csv"
XWALK=EXP/"kaggle/2026/team_crosswalk.csv"

def local_dates(target):
    cross=pd.read_csv(XWALK,usecols=["macfax_team_id","kaggle_team_id","status"],
                      dtype={"macfax_team_id":str,"kaggle_team_id":str})
    linked=defaultdict(set)
    for r in cross[cross.status.eq("matched")].itertuples(index=False):
        linked[r.macfax_team_id].add(r.kaggle_team_id)
    days=pd.read_csv(SEASONS,usecols=["Season","DayZero"])
    day={r.Season:datetime.strptime(r.DayZero,"%m/%d/%Y").date() for r in days.itertuples() if r.Season in HIST}
    results=pd.read_csv(BASE,usecols=["Season","DayNum","WTeamID","LTeamID","WScore","LScore"],
                        dtype={"WTeamID":str,"LTeamID":str})
    # Only regular/conference-tournament source tables; stop even there at the date ceiling.
    results=results[results.Season.isin(HIST)].copy()
    results["date"]=[day[y]+timedelta(days=int(n)) for y,n in zip(results.Season,results.DayNum,strict=True)]
    results=results[results.date.astype(str).le(results.Season.map(DATE))]
    index=defaultdict(set)
    for r in results.itertuples():
        index[r.Season,r.WTeamID,r.LTeamID,int(r.WScore),int(r.LScore)].add(r.date.isoformat())
    by_id={}
    for r in target.itertuples():
        day_limit=date.fromisoformat(DATE[int(r.season)])
        if len(linked[r.team_id])!=1 or len(linked[r.opp_id])!=1:
            by_id[r.game_id]=([], "stable crosswalk not available")
            continue
        a,b=(next(iter(linked[x])) for x in (r.team_id,r.opp_id))
        if r.opp_pts>r.pts:
            a,b,w,l=b,a,r.opp_pts,r.pts
        else:
            w,l=r.pts,r.opp_pts
        found=sorted(x for x in index[r.season,a,b,int(w),int(l)] if abs((date.fromisoformat(x)-day_limit).days)<=1)
        by_id[r.game_id]=(found,"matched season, both program IDs, oriented score and date within one day")
    return by_id

def main():
    home=pd.read_csv(AUDIT/"captures/games.csv.gz",usecols=["season","game_id","game_date","selection_sunday_date",
        "source","source_game_id","team_id","opp_id","pts","opp_pts","period_count","is_home"],
        dtype={k:str for k in ("game_id","source_game_id","team_id","opp_id")})
    home=home[flag(home.is_home)]
    target=home[home.game_date.eq(home.selection_sunday_date)|home.pts.eq(0)|home.opp_pts.eq(0)].copy()
    historic=pd.read_csv(EVIDENCE/"archived_target_game_metadata.csv",
            dtype={"id":str,"source_game_id":str,"home_team_id":str,"away_team_id":str})
    phase14=pd.read_csv(AUDIT/"cutoff_metadata_review.csv",dtype={"game_id":str})
    assert len(target)==67 and set(target.game_id)==set(phase14.game_id)
    archive={k:d for k,d in historic.groupby("id")}
    scores=local_dates(target)
    observed=[]
    zeros=set()
    for r in target.itertuples():
        y=int(r.season)
        recorded=archive[r.game_id]
        # Contrast the two archived copies before trusting an identity/tip.
        assert recorded.source_game_id.eq(r.source_game_id).all() and recorded.game_date.eq(r.game_date).all()
        assert recorded.home_team_id.eq(r.team_id).all() and recorded.away_team_id.eq(r.opp_id).all()
        old=list(recorded.root_date.dropna().unique())
        assert len(old)==1
        m=old[0]
        day_based=date.fromisoformat(DATE[y])
        cutoff=datetime.fromisoformat(DATE[y]+"T18:00").replace(tzinfo=ZoneInfo("America/New_York"))
        local=None
        if r.source=="espn" and "T" in m and m.endswith("Z"):
            local=datetime.fromisoformat(m).astimezone(ZoneInfo("America/New_York"))
        dates,basis=scores[r.game_id]
        admin=r.source_game_id in ADMIN
        same=r.game_date==r.selection_sunday_date
        strict=False
        if admin:
            zeros.add(r.source_game_id)
            official,url,note=ADMIN[r.source_game_id]
            assert abs((date.fromisoformat(official)-date.fromisoformat(r.game_date)).days)<=1
            state="confirmed_administrative"
        elif r.pts==0 or r.opp_pts==0:
            official,url,note=None,None,"Possible administrative score, unresolved"
            state="unresolved_administrative"
        else:
            assert same
            official=None
            url,note=BOOK.get(r.source_game_id,(None,"No trustworthy archive time of final availability"))
            if local and local.date()<day_based and dates==[local.date().isoformat()]:
                state="corroborated_prior_play_date"
                strict=True
                note="Same played date in regular-season source and archived provider tip, with agreeing teams and final score. Original date-based conservative policy applies at the corroborated venue day. No exact end timestamp."
            else:
                state="final_time_unverified"
        observed.append(dict(season=y,game_id=r.game_id,provider_game_id=r.source_game_id,provider=r.source,
            team_id=r.team_id,opponent_id=r.opp_id,stored_date=r.game_date,original_same_day=same,archived_provider_date=m,
            eastern_tip=local.isoformat() if local else None,forecast_eastern=cutoff.isoformat(),
            corroborating_regular_dates="|".join(dates),match_basis=basis,classification=state,
            competitive_final_availability_certified=False,admit_in_conservative_date_sensitivity=strict,
            official_administrative_date=official,authority_url=url,note=note))
    assert zeros==set(ADMIN)
    ledger=pd.DataFrame(observed).sort_values(["season","game_id"])
    output(EVIDENCE/"target_game_evidence.csv",ledger)
    agg=(ledger.groupby(["season","classification"],as_index=False).size().rename(columns={"size":"games"}))
    output(EVIDENCE/"target_game_counts.csv",agg)
    write_json(EVIDENCE/"target_game_sources.json",dict(
        original_same_day_games=int(ledger.original_same_day.sum()),
        official_broadcast_sources=BROADCAST,regular_season_source_sha256=sha(BASE),crosswalk_sha256=sha(XWALK),
        official_nmsu_shutdown=NMS23,
        exact_timestamp_policy="A scheduled tip, last database update or later recap is never a certified end or delivery timestamp.",
        date_policy="Earlier venue/local game date corroborated by both the archived timestamp and the local regular-season result with matching identity and final. Such rows qualify for the date sensitivity, independently of whether a wall-clock end was archived.",
        footage_or_outcome_tables_used=False))

if __name__=="__main__":
    main()
