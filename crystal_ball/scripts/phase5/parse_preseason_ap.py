"""Reconstruct private AP poll snapshots from NCAA records, with explicit completeness."""
import collections
import re
import subprocess

from cache_sources import CACHE
from common import RAW, RESULTS, DEVELOPMENT, TeamIndex, is_true, read_reference, read_evidence, write_csv, write_json, digest

AP_PDF = CACHE / "ncaa_di_records_ap.pdf"
CELL = re.compile(r"(?<!\S)(?:[tT]?\d{1,2}|-)(?!\S)")


def poll_columns(text):
    """NCAA PS and the fifth regular tabulation (MacFax labels this edition Week 6)."""
    editions = {}
    for page in text.split("\f"):
        start = re.match(r"\s*(20\d\d)-(\d\d)\n", page)
        if not start or "Week-by-Week AP Polls" not in page:
            continue
        season = int(start[1]) + 1
        if season not in DEVELOPMENT:
            continue
        lines = page.splitlines()
        h = next(i for i, line in enumerate(lines) if re.match(r"^\s*PS\s+\d", line))
        columns = list(re.finditer(r"PS|\d+", lines[h]))
        selected = {0: [], 5: []}
        for line in lines[h+1:]:
            if not line or line.startswith("Week-by-Week"):
                continue
            parts = re.split(r"\s{2,}", line.strip(), maxsplit=1)
            if len(parts) != 2:
                continue
            name, values = parts
            offset = line.index(values, len(name))
            for token in CELL.finditer(line[offset:]):
                raw = token.group()
                if raw == "-":
                    continue
                right = token.end() + offset
                column = min(range(len(columns)), key=lambda i: abs(right - columns[i].end()))
                if column in selected:
                    rank = int(raw.lstrip("tT"))
                    if 1 <= rank <= 25:
                        selected[column].append((name, rank))
        for key, i in (("preseason", 0), ("week6", 5)):
            editions[season, key] = (selected[i], columns[i].group())
    return editions


def completeness(ranks):
    """The printed ranks may naturally have skipped numbers after tied places."""
    n = 1
    frequencies = collections.Counter(ranks)
    for rank, copies in sorted(frequencies.items()):
        if rank != n or not 1 <= rank <= 25:
            return False
        n += copies
    return bool(frequencies and n >= 26)


def main():
    index = TeamIndex()
    sources = read_evidence("ap_evidence.json")
    pdf_text = subprocess.check_output(["pdftotext", "-layout", str(AP_PDF), "-"], text=True)
    editions = poll_columns(pdf_text)
    source_pdf = read_reference("document_sources.json")["ncaa_di_records_ap"]["url"]
    output, audits, failures = [], [], []
    for season in DEVELOPMENT:
        note = sources[str(season)]
        for kind in ("preseason", "week6"):
            found, printed_day = editions[season, kind]
            resolved, bad_names = {}, []
            for name, rank in found:
                try:
                    team_id = index.resolve(season, name)
                except ValueError:
                    bad_names.append(name)
                    continue
                if team_id in resolved:
                    raise ValueError(f"Duplicate PDF entry {season} {kind} {name}")
                resolved[team_id] = rank
            for name, expected_rank in note.get(kind + "_adjudications", {}).items():
                team_id = index.resolve(season, name)
                resolved[team_id] = expected_rank
            complete = not bad_names and completeness(resolved.values())
            known = {r["team_id"]: int(float(r["ap_poll_week6"])) for r in index.by_year[season] if r["ap_poll_week6"]}
            count = collections.Counter()
            votes_by_rank = {}
            if kind == "preseason" and note.get("votes_points"):
                values = note["votes_points"]
                if isinstance(values, list):
                    if sorted(resolved.values()) != list(range(1,26)) or len(values) != 25:
                        raise ValueError(f"Cannot join votes positionally for {season}")
                    votes_by_rank = dict(enumerate(values, 1))
                else:
                    votes_by_rank = {int(k): v for k, v in values.items()}
            votes_by_team, first_place = {}, {}
            if kind == "preseason":
                for name, rank, points, fpv in note.get("votes_teams", []):
                    team_id = index.resolve(season, name)
                    if resolved.get(team_id) != rank:
                        raise ValueError(f"Voting points source rank disagrees: {season} {name}")
                    votes_by_team[team_id] = points
                    first_place[team_id] = fpv
            for team in index.by_year[season]:
                team_id = team["team_id"]
                rank = resolved.get(team_id)
                status = "ranked" if rank is not None else "unranked" if complete else "source_incomplete"
                count[status] += 1
                if kind == "week6":
                    old = known.get(team_id)
                    if rank != old:
                        count["mismatches"] += 1
                        reason = ("legacy_missing_rank" if old is None else "rank_disagreement"
                                  if rank is not None else "legacy_rank_unconfirmed" if not complete
                                  else "legacy_extra_rank")
                        failures.append(dict(season=season, kind=kind, team_id=team_id, team=team["team"],
                                             source_rank=rank, legacy_rank=old, reason=reason))
                output.append(dict(season=season, kind=kind, team_id=team_id, team=team["team"], rank=rank,
                                   votes_points=votes_by_team.get(team_id, votes_by_rank.get(rank)),
                                   first_place_votes=(first_place.get(team_id, note.get("first_place", {}).get(
                                       str(rank), 0 if note.get("all_first_place_totals_known") else None))
                                       if rank is not None and kind == "preseason" else None),
                                   votes_source=note.get("votes_source", note.get("preseason_source", ""))
                                       if rank is not None and (team_id in votes_by_team or rank in votes_by_rank) else "",
                                   published_on=note.get(kind + "_date", ""),
                                   poll_record_book_date=f"{season-1}-12-{int(printed_day):02d}" if kind == "week6" else "",
                                   poll_completeness="complete" if complete else "incomplete",
                                   ranking_status=status, ranked_field_source=source_pdf,
                                   publication_or_adjudication_source=note.get(kind + "_source", "")))
            audits.append(dict(season=season, kind=kind, verified_ranked_teams=len(resolved),
                               poll_status="complete" if complete else "incomplete",
                               unresolved_names="|".join(sorted(bad_names)), legacy_ranked_teams=len(known) if kind=="week6" else "",
                               legacy_rank_disagreements=count["mismatches"] if kind=="week6" else "",
                               validated_unranked=count["unranked"], unknown_teams=count["source_incomplete"],
                               voting_points_rows=len(votes_by_team) or (sum(rank in votes_by_rank for rank in resolved.values()))))
    write_csv(RAW / "processed/ap_polls.csv", output)
    write_csv(RESULTS / "ap_season_coverage.csv", audits)
    write_csv(RESULTS / "ap_week6_mismatches.csv", failures,
              ["season", "kind", "team_id", "team", "source_rank", "legacy_rank", "reason"])
    write_json(RESULTS / "ap_manifest.json",
               dict(years=DEVELOPMENT, source_pdf_sha256=digest(AP_PDF), legacy_rank_used_as_validation_only=True,
                    week6_convention="Preseason as edition 1; NCAA fifth regular AP column; retains reported ties",
                    eligibility="Unranked only when full edition and school identities are verified"))


if __name__ == "__main__":
    main()
