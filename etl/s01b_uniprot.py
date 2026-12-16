"""Stage 1b — UniProtKB: names and identifier cross-references per receptor.

Fetched in batches from the `accessions` endpoint (single-entry requests are
rate-limited). For each receptor this records
  * the protein and gene names used by the search index (stage 10);
  * the Ensembl gene id(s) UniProt cross-references, which stages 2 and 4 use
    to join the Human Protein Atlas and Open Targets by identifier instead of
    by gene symbol;
  * whether the accession is still current.

IDENTIFIER POLICY (reported in the manifest):
  * no Ensembl gene in UniProt     -> the receptor carries no HPA / Open Targets data;
  * several Ensembl genes          -> every one is kept in `ensemblIds`; the id
    used is the first one present in the Human Protein Atlas table (stage 2),
    and the receptor is listed as ambiguous;
  * accession not returned by UniProt -> listed; no cross-references.

Source: https://rest.uniprot.org  (CC BY 4.0)
"""

from __future__ import annotations

import datetime as dt
import json
import time

import httpx

from common import CACHE_DIR, USER_AGENT, read_out, record_report, record_source, write_out

URL = "https://rest.uniprot.org/uniprotkb/accessions"
CACHE = CACHE_DIR / "uniprot-entries.json"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()


def fetch_entries(accessions: list[str]) -> tuple[dict[str, dict], str | None]:
    known: dict = json.loads(CACHE.read_text()) if CACHE.exists() else {"release": None, "entries": {}}
    todo = [a for a in accessions if a not in known["entries"]]
    with httpx.Client(timeout=120, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}) as client:
        for i in range(0, len(todo), 100):
            chunk = todo[i : i + 100]
            for attempt in range(5):
                try:
                    resp = client.get(URL, params={"accessions": ",".join(chunk), "size": 100})
                    resp.raise_for_status()
                    break
                except Exception as exc:  # noqa: BLE001
                    if attempt == 4:
                        raise SystemExit(f"UniProt batch request failed: {exc}") from exc
                    time.sleep(5 * (attempt + 1))
            known["release"] = resp.headers.get("x-uniprot-release") or known["release"]
            known["releaseDate"] = resp.headers.get("x-uniprot-release-date") or known.get("releaseDate")
            got = {e["primaryAccession"]: e for e in resp.json().get("results", [])}
            for acc in chunk:
                known["entries"][acc] = got.get(acc)
            time.sleep(1.0)
            print(f"  [{min(i + 100, len(todo))}/{len(todo)}]")
    CACHE.write_text(json.dumps(known))
    return {a: known["entries"].get(a) for a in accessions}, known.get("release")


def names_of(entry: dict) -> list[str]:
    names: list[str] = []
    desc = entry.get("proteinDescription") or {}

    def take(block: dict) -> None:
        full = (block.get("fullName") or {}).get("value")
        if full:
            names.append(full)
        for sh in block.get("shortNames") or []:
            if sh.get("value"):
                names.append(sh["value"])

    if desc.get("recommendedName"):
        take(desc["recommendedName"])
    for alt in desc.get("alternativeNames") or []:
        take(alt)
    for cd in desc.get("cdAntigenNames") or []:
        if cd.get("value"):
            names.append(cd["value"])
    for gene in entry.get("genes") or []:
        gn = (gene.get("geneName") or {}).get("value")
        if gn:
            names.append(gn)
        for syn in gene.get("synonyms") or []:
            if syn.get("value"):
                names.append(syn["value"])
    return names


def ensembl_genes(entry: dict) -> list[str]:
    ids: list[str] = []
    for x in entry.get("uniProtKBCrossReferences") or []:
        if x.get("database") != "Ensembl":
            continue
        for prop in x.get("properties") or []:
            if prop.get("key") == "GeneId" and prop.get("value"):
                gid = prop["value"].split(".")[0]
                if gid not in ids:
                    ids.append(gid)
    return ids


def xref_ids(entry: dict, database: str) -> list[str]:
    return [x["id"] for x in entry.get("uniProtKBCrossReferences") or [] if x.get("database") == database and x.get("id")]


def main() -> None:
    print("=== Helix7 ETL stage 1b: UniProtKB names and cross-references ===")
    receptors = read_out("receptors.json")
    entries, release = fetch_entries(sorted({r["uniprot"] for r in receptors if r.get("uniprot")}))

    absent, no_ensembl, several = [], [], {}
    for r in receptors:
        e = entries.get(r.get("uniprot"))
        if not e:
            absent.append(f"{r['gene']} ({r.get('uniprot')})")
            r["uniprotNames"], r["ensemblIds"] = [], []
            continue
        r["uniprotNames"] = names_of(e)
        r["uniprotEntryType"] = e.get("entryType")
        r["ensemblIds"] = ensembl_genes(e)
        r["ncbiGeneIds"] = xref_ids(e, "GeneID")
        r["hgncIds"] = xref_ids(e, "HGNC")
        if not r["ensemblIds"]:
            no_ensembl.append(r["gene"])
        elif len(r["ensemblIds"]) > 1:
            several[r["gene"]] = r["ensemblIds"]

    record_source("UniProtKB", version=release, retrievedAt=RETRIEVED, endpoint=URL)
    record_report(
        "uniprotMapping",
        {
            "receptors": len(receptors),
            "accessionNotReturned": absent,
            "noEnsemblGene": sorted(no_ensembl),
            "noNcbiGeneId": sorted(r["gene"] for r in receptors if not r.get("ncbiGeneIds")),
            "severalNcbiGeneIds": {r["gene"]: r["ncbiGeneIds"] for r in receptors if len(r.get("ncbiGeneIds") or []) > 1},
            "severalEnsemblGenes": several,
        },
    )
    print(f"· UniProt release {release}; not returned: {len(absent)}; no Ensembl gene: {len(no_ensembl)}; several Ensembl genes: {len(several)}")
    write_out("receptors.json", receptors)


if __name__ == "__main__":
    main()
