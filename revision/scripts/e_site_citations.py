"""E: resolve every DOI the site itself cites against PubMed.

For each DOI: esearch `<doi>[AID]` -> PMID -> esummary. Prints the PubMed
record so the citation text in src/lib/sources.ts can be compared by eye and
by the `check` column (first author surname, year, journal, first page).
A DOI PubMed does not return prints NOT FOUND (that is what a wrong DOI reads).

Usage: python3 -I e_site_citations.py <doi> [<doi> ...]   (network: NCBI only)
"""
import json
import sys
import time
import urllib.parse
import urllib.request

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def get(path: str, **params) -> dict:
    url = f"{EUTILS}/{path}?{urllib.parse.urlencode({**params, 'retmode': 'json'})}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "citation-check/1.0"}), timeout=60) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"NCBI failed for {url}")


for doi in sys.argv[1:]:
    ids = get("esearch.fcgi", db="pubmed", term=f"{doi}[AID]")["esearchresult"]["idlist"]
    time.sleep(0.4)
    if len(ids) != 1:
        print(f"{doi}\tNOT FOUND (esearch returned {len(ids)} ids)")
        continue
    rec = get("esummary.fcgi", db="pubmed", id=ids[0])["result"][ids[0]]
    time.sleep(0.4)
    print("\t".join([doi, f"PMID {ids[0]}", rec["authors"][0]["name"], rec["pubdate"], rec["source"],
                     f"{rec.get('volume')}({rec.get('issue')}):{rec.get('pages')}", rec["title"]]))
