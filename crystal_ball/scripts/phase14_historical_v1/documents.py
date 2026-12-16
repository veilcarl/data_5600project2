"""Restore only the approved, pre-tournament bracket PDFs with their pinned hashes."""
from pathlib import Path
from urllib.request import urlopen

from common14 import AUDIT, js, publish, sha

DOCS=AUDIT/"documents"

def main():
    # Original access ledgers include attempts rejected on permissions or timestamp.
    meta=js(DOCS/"document_attempts.json")|js(DOCS/"additional_attempts.json")
    meta["2025_ovc"]=next(r for r in js(DOCS/"ovc_attempts.json") if "sha256" in r)
    for name in ("2022","2023_announced","2024","2025_ovc","2025","2026_announced"):
        record=meta[name]
        path=DOCS/f"{name}.pdf"
        if not path.exists():
            with urlopen(record["url"],timeout=20) as response:
                data=response.read(record["bytes"]+1)
            import hashlib
            assert len(data)==record["bytes"] and hashlib.sha256(data).hexdigest()==record["sha256"]
            publish(path,data)
        assert sha(path)==record["sha256"]

if __name__=="__main__":
    main()
