"""Prepare source-verified AP predictors with explicit rank and vote missingness."""
from collections import Counter, defaultdict

from paths import DEVELOPMENT, OLD, RAW, RESULTS, digest, read_csv, write_csv, write_json


def poll_features(preseason, week6):
    a, b = preseason, week6
    for row in (a,b):
        status = row["ranking_status"]
        if status == "unranked" and row["poll_completeness"] != "complete":
            raise ValueError("Unranked status requires a complete poll")
        if bool(row["rank"]) != (status == "ranked"):
            raise ValueError("Rank and status disagree")
    coverage = ("unranked_no_ranked_vote_record" if a["ranking_status"] == "unranked" else
                "verified_ranked_points" if a["votes_points"] else "missing_ranked_points"
                if a["ranking_status"] == "ranked" else "poll_incomplete")
    trend = f"{a['ranking_status']}_to_{b['ranking_status']}"
    out = dict(preseason_votes=a["votes_points"], preseason_vote_status=coverage,
               preseason_vote_source=a["votes_source"], rank_transition=trend,
               ranked_change_preseason_minus_week6=int(a["rank"]) - int(b["rank"]) if a["rank"] and b["rank"] else None)
    for prefix, row in (("preseason",a),("week6",b)):
        out.update({f"{prefix}_{name}": row[key] for name,key in (
            ("rank","rank"),("status","ranking_status"),("publication_date","published_on"),
            ("printed_date","poll_record_book_date"),("poll_completeness","poll_completeness"),
            ("field_source","ranked_field_source"),("date_or_adjudication_source","publication_or_adjudication_source"))})
        out[f"{prefix}_publication_date_verified"] = bool(row["published_on"])
    return out


def main():
    source = OLD/"processed/ap_polls.csv"
    distinct = defaultdict(dict)
    for row in read_csv(source):
        key = (int(row["season"]),row["team_id"])
        if key[0] not in DEVELOPMENT or row["kind"] in distinct[key]:
            raise ValueError(f"Unexpected or duplicate input poll row: {key}")
        distinct[key][row["kind"]] = row
    result = []
    cover = defaultdict(Counter)
    for (y,tid), edition in sorted(distinct.items(), key=lambda entry:(entry[0][0], int(entry[0][1]))):
        a,b=edition["preseason"],edition["week6"]
        data = poll_features(a,b)
        if any(row["published_on"] and row["published_on"] >= f"{y}-01-01" for row in (a,b)):
            raise ValueError(f"Poll published after fall period {y}")
        result.append(dict(season=y,team_id=tid,**data))
        c=cover[y]
        for pre in ("preseason","week6"):
            c[f"{pre}_ranked"] += data[f"{pre}_status"]=="ranked"
            c[f"{pre}_unknown"] += data[f"{pre}_status"] not in ("ranked","unranked")
            c[f"{pre}_dated"] += data[f"{pre}_publication_date_verified"]
        c["verified_votes"] += data["preseason_vote_status"]=="verified_ranked_points"
        c["ranking_changes_numeric"] += data["ranked_change_preseason_minus_week6"] is not None
        c["rows"] += 1
    dest=RAW/"ap/independent_ap_predictors.csv"
    write_csv(dest,result)
    write_csv(RESULTS/"ap_predictor_coverage.csv", [dict(season=y,**cover[y]) for y in DEVELOPMENT])
    write_json(RESULTS/"ap_predictor_manifest.json",dict(source_sha256=digest(source),output_sha256=digest(dest),
        rows=len(result),source_terms="https://www.ncaa.org/terms-of-service/",
        scope="Private noncommercial coursework, retain all source notices; verify redistribution rights separately.",
        ranking_change="Preseason rank minus Week 6 rank when ranked in both. Unranked transitions stored categorically.",
        legacy_v3_rank_written=False))


if __name__=="__main__":
    main()
