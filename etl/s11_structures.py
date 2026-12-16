"""Stage 11 — check every structure against the RCSB PDB.

INCLUSION RULE. A receptor's structure list and structure count are the
structures GPCRdb has curated for it (human receptor, annotated state, ligand
and preferred chain — what the viewer needs). GPCRdb curates only entries that
contain the receptor's transmembrane domain and lags the PDB by weeks.

This stage asks the RCSB which entries map to the receptor's UniProt accession
(SIFTS) and records, separately:
  * `otherPdbEntries` — entries at RCSB that GPCRdb does not list (new
    releases, isolated fragments or peptides). Shown as a list, not counted.
  * for each GPCRdb entry, whether it exists at RCSB and whether RCSB maps it
    to this accession (`rcsbStatus`).

Source: https://search.rcsb.org , https://data.rcsb.org  (CC0 1.0)
"""

from __future__ import annotations

import datetime as dt
import time

from common import post_json, read_out, record_report, record_source, write_out

SEARCH = "https://search.rcsb.org/rcsbsearch/v2/query"
GRAPHQL = "https://data.rcsb.org/graphql"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

ENTRY_QUERY = """
query Entries($ids: [String!]!) {
  entries(entry_ids: $ids) {
    rcsb_id
    struct { title }
    rcsb_accession_info { initial_release_date }
    exptl { method }
  }
}
"""


def entries_for_accession(accession: str) -> list[str] | None:
    payload = {
        "query": {
            "type": "group",
            "logical_operator": "and",
            "nodes": [
                {"type": "terminal", "service": "text", "parameters": {
                    "attribute": "rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers.database_accession",
                    "operator": "exact_match", "value": accession}},
                {"type": "terminal", "service": "text", "parameters": {
                    "attribute": "rcsb_polymer_entity_container_identifiers.reference_sequence_identifiers.database_name",
                    "operator": "exact_match", "value": "UniProt"}},
            ],
        },
        "return_type": "entry",
        "request_options": {"return_all_hits": True},
    }
    data = post_json(SEARCH, payload, timeout=60, empty_ok=True)
    if data is None:
        return None
    return sorted(hit["identifier"] for hit in data.get("result_set", []))


def entry_details(ids: list[str]) -> dict[str, dict]:
    """Title, release date and method per entry. A batch RCSB does not answer
    stops the build: an unanswered batch must never read as "not found"."""
    out: dict[str, dict] = {}
    for i in range(0, len(ids), 150):
        chunk = ids[i : i + 150]
        entries = None
        for attempt in range(6):
            data = post_json(GRAPHQL, {"query": ENTRY_QUERY, "variables": {"ids": chunk}}, timeout=90)
            entries = ((data or {}).get("data") or {}).get("entries")
            if entries is not None:
                break
            time.sleep(10 * (attempt + 1))
        if entries is None:
            raise SystemExit(f"RCSB data API gave no answer for entries {chunk[0]}..{chunk[-1]}")
        for e in entries:
            if e:
                out[e["rcsb_id"]] = {
                    "title": (e.get("struct") or {}).get("title"),
                    "releaseDate": ((e.get("rcsb_accession_info") or {}).get("initial_release_date") or "")[:10] or None,
                    "method": ", ".join(x["method"] for x in (e.get("exptl") or []) if x.get("method")) or None,
                }
        time.sleep(0.5)
    return out


def main() -> None:
    print("=== Helix7 ETL stage 11: RCSB PDB cross-check ===")
    receptors = read_out("receptors.json")

    rcsb_for: dict[str, list[str]] = {}
    failed: list[str] = []
    for i, r in enumerate(receptors, 1):
        hits = entries_for_accession(r["uniprot"]) if r.get("uniprot") else []
        if hits is None:
            failed.append(r["gene"])
            hits = []
        rcsb_for[r["_id"]] = hits
        if i % 200 == 0 or i == len(receptors):
            print(f"  [{i}/{len(receptors)}]")
    if failed:
        raise SystemExit(f"RCSB search failed for {len(failed)} receptors, e.g. {failed[:5]}")

    all_ids = sorted(
        {s["pdbId"] for r in receptors for s in r["structures"]}
        | {p for hits in rcsb_for.values() for p in hits}
    )
    details = entry_details(all_ids)
    print(f"· {len(all_ids)} distinct PDB ids; {len(details)} resolve at RCSB")

    not_at_rcsb, not_mapped, other_total = [], [], 0
    for r in receptors:
        mapped = set(rcsb_for[r["_id"]])
        listed = set()
        for s in r["structures"]:
            pid = s["pdbId"]
            listed.add(pid)
            if pid not in details:
                s["rcsbStatus"] = "not found at RCSB"
                not_at_rcsb.append(f"{r['gene']}:{pid}")
            elif pid not in mapped:
                s["rcsbStatus"] = "at RCSB, not mapped to this UniProt accession"
                not_mapped.append(f"{r['gene']}:{pid}")
            else:
                s["rcsbStatus"] = "at RCSB, mapped to this UniProt accession"
        other = sorted(mapped - listed)
        r["otherPdbEntries"] = [{"pdbId": p, **details.get(p, {})} for p in other]
        other_total += len(other)

    record_source("RCSB PDB", version="live search and data API", retrievedAt=RETRIEVED)
    record_report(
        "structures",
        {
            "rule": "count = structures curated by GPCRdb for the human receptor; RCSB entries mapped to the accession but absent from GPCRdb are listed separately and not counted",
            "gpcrdbStructures": sum(len(r["structures"]) for r in receptors),
            "distinctGpcrdbPdbIds": len({s["pdbId"] for r in receptors for s in r["structures"]}),
            "receptorsWithStructure": sum(1 for r in receptors if r["structures"]),
            "gpcrdbEntriesNotFoundAtRcsb": not_at_rcsb,
            "gpcrdbEntriesNotMappedToAccessionAtRcsb": not_mapped,
            "otherPdbEntries": other_total,
            "receptorsWithOtherPdbEntries": sum(1 for r in receptors if r["otherPdbEntries"]),
        },
    )
    print(
        f"· GPCRdb structures: {sum(len(r['structures']) for r in receptors)}; "
        f"not at RCSB: {len(not_at_rcsb)}; not mapped to the accession: {len(not_mapped)}; "
        f"RCSB-only entries: {other_total}"
    )
    write_out("receptors.json", receptors)


if __name__ == "__main__":
    main()
