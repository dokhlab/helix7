"""Stage 21 — references: validate every PubMed id and build reference lists.

1. Collect every PubMed id cited by a record or one of its measurements.
   Composite ids ("12388666|8301582") were already split in stage 20.
2. Resolve each id with NCBI E-utilities esummary (batches of 200, cached in
   cache/pubmed-esummary.json). An id NCBI does not return is INVALID: it is
   removed from the record, listed in the manifest, and the record falls back
   to its DOI, patent or source record id.
3. Per receptor, rank the papers cited by its records:
     a. number of that receptor's records citing the paper (desc),
     b. publication year (newest first),
     c. PubMed id (highest first).
   The first REFERENCES_PER_RECEPTOR are stored on the receptor with first
   author, title, journal and year; `referenceCount` is the full number.
   All references go to out/references.json (table `refs`).

Source: https://eutils.ncbi.nlm.nih.gov  (NCBI/NLM)
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import time
from collections import Counter, defaultdict

import httpx

from common import CACHE_DIR, USER_AGENT, read_out, record_report, record_source, write_out

ESUMMARY = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
CACHE = CACHE_DIR / "pubmed-esummary.json"
REFERENCES_PER_RECEPTOR = 100
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()
API_KEY = os.environ.get("NCBI_API_KEY")
DELAY = 0.12 if API_KEY else 0.36  # NCBI: 10 requests/s with a key, 3 without


def summarize(pmids: list[str]) -> dict[str, dict | None]:
    """pmid -> {title, firstAuthor, authors, journal, year, doi} or None (invalid)."""
    known: dict[str, dict | None] = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    todo = [p for p in pmids if p not in known]
    if todo:
        print(f"· resolving {len(todo)} PubMed ids with esummary")
    with httpx.Client(timeout=90, headers={"User-Agent": USER_AGENT}) as client:
        for i in range(0, len(todo), 200):
            chunk = todo[i : i + 200]
            params = {"db": "pubmed", "id": ",".join(chunk), "retmode": "json"}
            if API_KEY:
                params["api_key"] = API_KEY
            for attempt in range(5):
                try:
                    resp = client.post(ESUMMARY, data=params)
                    resp.raise_for_status()
                    result = resp.json()["result"]
                    break
                except Exception as exc:  # noqa: BLE001
                    if attempt == 4:
                        raise SystemExit(f"esummary failed: {exc}") from exc
                    time.sleep(2 * (attempt + 1))
            for pmid in chunk:
                rec = result.get(pmid)
                if not rec or rec.get("error"):
                    known[pmid] = None
                    continue
                authors = [a["name"] for a in rec.get("authors") or [] if a.get("authtype") == "Author"]
                year = re.match(r"(\d{4})", rec.get("pubdate") or "")
                doi = next((x["value"] for x in rec.get("articleids") or [] if x.get("idtype") == "doi"), None)
                known[pmid] = {
                    "title": (rec.get("title") or "").strip(),
                    "firstAuthor": authors[0] if authors else None,
                    "authorCount": len(authors),
                    "journal": rec.get("source"),
                    "year": int(year.group(1)) if year else None,
                    "doi": doi,
                    "pubTypes": rec.get("pubtype") or [],
                }
            time.sleep(DELAY)
            if (i // 200) % 25 == 0:
                CACHE.write_text(json.dumps(known))
                print(f"  [{min(i + 200, len(todo))}/{len(todo)}]")
    CACHE.write_text(json.dumps(known))
    return {p: known[p] for p in pmids}


def main() -> None:
    print("=== Helix7 ETL stage 21: references ===")
    receptors = read_out("receptors.json")
    acts = read_out("bioactivities.json")

    cited: set[str] = set()
    malformed: list[str] = []
    for b in acts:
        for p in list(b.get("referencePmids") or []) + [p for m in b.get("measurements") or [] for p in m.get("pmids") or []]:
            if re.fullmatch(r"[1-9]\d{0,8}", p):
                cited.add(p)
            else:
                malformed.append(p)
    print(f"· {len(cited)} distinct PubMed ids cited; {len(malformed)} malformed")
    info = summarize(sorted(cited, key=int))
    invalid = sorted((p for p, v in info.items() if v is None), key=int)
    print(f"· {len(invalid)} PubMed ids not found at NCBI")

    bad = set(invalid) | set(malformed)
    stripped = 0
    per_receptor: dict[str, Counter] = defaultdict(Counter)
    for b in acts:
        before = list(b.get("referencePmids") or [])
        b["referencePmids"] = [p for p in before if p not in bad]
        b["referencePmid"] = b["referencePmids"][0] if b["referencePmids"] else None
        stripped += len(before) - len(b["referencePmids"])
        for m in b.get("measurements") or []:
            m["pmids"] = [p for p in m.get("pmids") or [] if p not in bad]
        if not b.get("referenceDoi") and b["referencePmid"] and info[b["referencePmid"]].get("doi"):
            b["referenceDoi"] = info[b["referencePmid"]]["doi"]
        b["referenceKind"] = (
            "PubMed" if b["referencePmids"] else "DOI" if b.get("referenceDoi")
            else "patent" if b.get("referencePatent") else "source record"
        )
        # PubMed's own publication type: a value cited from a review is a
        # secondary report of a measurement made elsewhere. Shown, not removed.
        b["referenceIsReview"] = any("Review" in (info[p].get("pubTypes") or []) for p in b["referencePmids"])
        for p in b["referencePmids"]:
            per_receptor[b["receptorId"]][p] += 1

    refs = []
    cited_by: dict[str, int] = Counter()
    for counts in per_receptor.values():
        for p in counts:
            cited_by[p] += 1
    for p in sorted(cited - bad, key=int):
        refs.append({"_id": p, "pmid": p, **info[p], "receptorCount": cited_by.get(p, 0)})

    for r in receptors:
        counts = per_receptor.get(r["_id"], Counter())
        ranked = sorted(counts, key=lambda p: (-counts[p], -(info[p].get("year") or 0), -int(p)))
        r["referenceCount"] = len(ranked)
        r["keyReferences"] = [
            {"pmid": p, "nRecords": counts[p], **{k: info[p].get(k) for k in ("title", "firstAuthor", "authorCount", "journal", "year", "doi")},
             "isReview": "Review" in (info[p].get("pubTypes") or [])}
            for p in ranked[:REFERENCES_PER_RECEPTOR]
        ]

    kinds = Counter(b["referenceKind"] for b in acts)
    quant_kinds = Counter(b["referenceKind"] for b in acts if b.get("valueNm") is not None)
    record_source("PubMed", version="live E-utilities esummary", retrievedAt=RETRIEVED)
    record_report(
        "references",
        {
            "distinctPmidsCited": len(cited),
            "validPmids": len(cited) - len(set(invalid)),
            "recordsCitingAReview": sum(1 for b in acts if b.get("referenceIsReview")),
            "reviewsAmongReferences": sum(1 for p in cited - bad if "Review" in (info[p].get("pubTypes") or [])),
            "malformedIds": sorted(set(malformed))[:50],
            "malformedCount": len(malformed),
            "invalidPmids": invalid,
            "citationsRemovedAsInvalid": stripped,
            "recordsByReferenceKind": dict(kinds),
            "quantitativeRecordsByReferenceKind": dict(quant_kinds),
            "rankingRule": "per receptor: records citing the paper (desc), then year (desc), then PubMed id (desc)",
            "perReceptorLimit": REFERENCES_PER_RECEPTOR,
            "receptorsOverLimit": sum(1 for r in receptors if r["referenceCount"] > REFERENCES_PER_RECEPTOR),
            "maxReferencesOnOneReceptor": max((r["referenceCount"] for r in receptors), default=0),
        },
    )
    print(f"· records by reference kind: {dict(kinds)}")
    write_out("receptors.json", receptors)
    write_out("bioactivities.json", acts)
    write_out("references.json", refs)


if __name__ == "__main__":
    main()
