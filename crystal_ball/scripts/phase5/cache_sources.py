"""Cache individually reviewed public PDFs for private noncommercial research."""
import argparse
import json
from urllib.request import Request, urlopen

from common import RAW, REFERENCE, digest, publish, read_reference, write_json

CACHE = RAW / "documents"
LIMIT = 32 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", help="Exact source IDs to fetch; defaults to the allowlist")
    args = parser.parse_args()
    sources = read_reference("document_sources.json")
    for source_id in args.ids or sources:
        note = sources[source_id]
        path = CACHE / f"{source_id}.pdf"
        meta = path.with_suffix(".json")
        if meta.exists():
            info = json.loads(meta.read_text())
            if info["url"] != note["url"] or info["sha256"] != digest(path):
                raise ValueError(f"Cached document failed integrity check: {source_id}")
        else:
            if not path.exists():
                request = Request(note["url"], headers={"User-Agent": "CrystalBallCourseResearch/1.0"})
                with urlopen(request, timeout=30) as result:
                    data = result.read(LIMIT + 1)
                if len(data) > LIMIT or not data.startswith(b"%PDF-"):
                    raise ValueError(f"Invalid or oversized PDF: {source_id}")
                publish(path, data)
            info = dict(note, sha256=digest(path), bytes=path.stat().st_size)
            write_json(meta, info)
        print(source_id, info["bytes"], info["sha256"])


if __name__ == "__main__":
    main()
