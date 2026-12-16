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
from collections import Counter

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


ENTITY_QUERY = """
query Entry($id: String!) {
  entry(entry_id: $id) {
    polymer_entities {
      rcsb_polymer_entity { pdbx_description }
      rcsb_entity_source_organism { scientific_name rcsb_gene_name { value } }
      rcsb_polymer_entity_container_identifiers { uniprot_ids }
    }
  }
}
"""


def classify_unmapped(pdb_id: str, title: str | None, gene: str) -> tuple[str, str]:
    """Why RCSB does not map a GPCRdb-curated entry to the receptor's accession.

    Read from the entry's own polymer entities at RCSB; the rule is applied in
    this order and the note quotes what RCSB holds:
      1. the entry title says "consensus": an engineered consensus receptor that
         GPCRdb files under the nearest human receptor. It is not a structure
         of the native protein, so it is listed and NOT counted.
      2. an entity carries the receptor's gene name, or its description names a
         receptor and its organism is Homo sapiens:
           - RCSB gives it another accession (a splice-variant or unreviewed
             entry of the same gene, or only the fusion partner's accession);
           - or RCSB gives it no accession (engineered or fused construct).
         These are structures of the human receptor and stay counted.
      3. anything else is "unresolved" and stays counted, flagged.
    """
    data = post_json(GRAPHQL, {"query": ENTITY_QUERY, "variables": {"id": pdb_id}}, timeout=90)
    entities = (((data or {}).get("data") or {}).get("entry") or {}).get("polymer_entities")
    if entities is None:
        raise SystemExit(f"RCSB data API gave no entities for {pdb_id}")
    if "consensus" in (title or "").lower():
        return "consensus construct", "engineered consensus receptor, not the native protein (RCSB entry title)"
    best: tuple[str, str] | None = None
    for e in entities:
        desc = (e.get("rcsb_polymer_entity") or {}).get("pdbx_description") or ""
        orgs = sorted({o["scientific_name"] for o in e.get("rcsb_entity_source_organism") or [] if o.get("scientific_name")})
        genes = {g["value"].upper() for o in e.get("rcsb_entity_source_organism") or [] for g in (o.get("rcsb_gene_name") or [])}
        accs = (e.get("rcsb_polymer_entity_container_identifiers") or {}).get("uniprot_ids") or []
        named = gene.upper() in genes or (gene.upper() in desc.upper()) or "receptor" in desc.lower()
        if not named or "Homo sapiens" not in orgs:
            continue
        if accs:
            found = ("receptor entity mapped to another accession",
                     f"RCSB maps the entity '{desc}' to {', '.join(accs)}")
        else:
            found = ("human receptor construct without accession",
                     f"RCSB assigns no UniProt accession to the entity '{desc}'")
        if gene.upper() in genes or best is None:
            best = found
    return best or ("unresolved", "no entity of this entry could be matched to the receptor")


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
                s["rcsbClass"], s["rcsbNote"] = classify_unmapped(pid, details[pid].get("title"), r["gene"])
                s["nativeReceptor"] = s["rcsbClass"] != "consensus construct"
                not_mapped.append(f"{r['gene']}:{pid}:{s['rcsbClass']}")
            else:
                s["rcsbStatus"] = "at RCSB, mapped to this UniProt accession"
        # the count is of structures of the native receptor
        r["engineeredStructureCount"] = sum(1 for s in r["structures"] if s.get("nativeReceptor") is False)
        r["structureCount"] = len(r["structures"]) - r["engineeredStructureCount"]
        r["hasExperimentalStructure"] = r["structureCount"] > 0
        other = sorted(mapped - listed)
        r["otherPdbEntries"] = [{"pdbId": p, **details.get(p, {})} for p in other]
        other_total += len(other)

    record_source("RCSB PDB", version="live search and data API", retrievedAt=RETRIEVED)
    record_report(
        "structures",
        {
            "rule": "count = structures curated by GPCRdb for the human receptor, less engineered consensus constructs; RCSB entries mapped to the accession but absent from GPCRdb are listed separately and not counted",
            "gpcrdbStructures": sum(len(r["structures"]) for r in receptors),
            "countedStructures": sum(r["structureCount"] for r in receptors),
            "consensusConstructsNotCounted": sum(r["engineeredStructureCount"] for r in receptors),
            "notMappedByClass": dict(Counter(x.rsplit(":", 1)[1] for x in not_mapped)),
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
