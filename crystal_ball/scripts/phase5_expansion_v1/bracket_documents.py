"""Cache only the individually reviewed selection-era bracket documents."""
import ssl
from urllib.error import URLError
from urllib.request import urlopen

from paths import RAW, REFERENCE, digest, paragraphs, write_json
from common import publish

PATH=RAW/"brackets/documents"


def main():
    for year,url in paragraphs(REFERENCE/"bracket_documents.json").items():
        dest=PATH/f"{year}.pdf"
        manifest=dest.with_suffix(".json")
        if manifest.exists() and not dest.exists():
            meta=paragraphs(manifest)
            if meta.get("access") != "browser_verified_local_tls_failed" or meta["source"] != url:
                raise ValueError(f"Missing cached bracket {year}")
            continue
        if not dest.exists():
            try:
                with urlopen(url,timeout=25) as response:
                    content=response.read(8*1024*1024+1)
            except URLError as error:
                if year != "2011" or not isinstance(error.reason,ssl.SSLCertVerificationError):
                    raise
                write_json(manifest,dict(season=2011,source=url,access="browser_verified_local_tls_failed",bytes=0,
                    reuse="Typed factual bracket layout reviewed in the browser. Local cache TLS certificate expired."))
                continue
            if len(content)>8*1024*1024 or not content.startswith(b"%PDF-"):
                raise ValueError(f"Bad PDF for {year}")
            publish(dest,content)
        meta=dict(season=int(year),source=url,sha256=digest(dest),bytes=dest.stat().st_size,
                  reuse="Private research source evidence. Retain original publisher notices.")
        write_json(manifest,meta)


if __name__=="__main__":
    main()
