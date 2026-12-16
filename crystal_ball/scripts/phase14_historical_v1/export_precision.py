"""Reconcile archived and live numerical values using the exact v3 CSV writer format."""
import pandas as pd
from common14 import AUDIT, CORE, HIST, KEY, ROOT, output, read_projected, v3

COLUMNS=sorted((set(CORE)-{"wab_z"})|{"adj_tempo","wab","ap_poll_week6"})
EXPORT="%.6f"

def main():
    legacy=read_projected(ROOT/"data/interim/base.csv",KEY+COLUMNS,{"team_id":str})
    live=read_projected(AUDIT/"captures/ratings.csv.gz",KEY+COLUMNS,{"team_id":str})
    base=v3().loc[lambda x:x.season.isin(HIST),KEY+["made_tournament"]+COLUMNS]
    ent=base.made_tournament.eq(True)
    rows=[]
    for kind,candidate in (("legacy_interim_archive",legacy),("current_readonly_macfax",live)):
        d=base.merge(candidate,on=KEY,validate="one_to_one",how="left",suffixes=("_pinned","_source"))
        for f in COLUMNS:
            raw=d[f+"_source"]
            published=raw.map(lambda x:float(EXPORT%x))
            old=d[f+"_pinned"]
            matched=old.eq(published)|(old.isna()&published.isna())
            for y in HIST:
                season=d.season.eq(y)
                mask=season&ent
                rows.append(dict(source=kind,season=y,feature=f,entrant_rows=mask.sum(),
                                 national_rows=season.sum(),entrant_mismatches=(mask&~matched).sum(),
                                 national_mismatches=(season&~matched).sum(),
                                 max_entrant_abs_difference=(old[mask]-published[mask]).abs().max()))
    report=pd.DataFrame(rows)
    assert report[report.source.eq("legacy_interim_archive")].national_mismatches.sum()==0
    output(AUDIT/"rating_export_precision_audit.csv",report)

if __name__=="__main__":
    main()
