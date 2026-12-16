"""Stage 3 — IUPAC/BPS Guide to Pharmacology: ligands and quantitative assay data.

GtoPdb is the authority for *how* a ligand acts (agonist / partial agonist /
antagonist / inverse agonist / allosteric modulator), which ChEMBL does not
annotate consistently. Each interaction carries an affinity and, usually, the
PubMed ID of the paper it was measured in — this is what powers both the
pharmacology tab and the per-receptor reference library.

Source: https://www.guidetopharmacology.org  (CC BY-SA 4.0)
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import httpx

from rules import text_rules
from common import CACHE_DIR, ETL_DIR, USER_AGENT, read_out, record_source, strip_html, write_out

BULK = CACHE_DIR / "bulk"
BULK.mkdir(parents=True, exist_ok=True)
INTERACTIONS_URL = "https://www.guidetopharmacology.org/DATA/interactions.csv"
LIGANDS_URL = "https://www.guidetopharmacology.org/DATA/ligands.csv"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

PROVENANCE = {
    "source": "GtoPdb",
    "url": "https://www.guidetopharmacology.org",
    "license": "CC BY-SA 4.0 (contents) and Open Data Commons ODbL (database) — IUPHAR/BPS Guide to PHARMACOLOGY",
    "retrievedAt": RETRIEVED,
}

# (Type, Action) -> normalized pharmacological action.
ACTION_FROM_ACTION = {
    "full agonist": "Agonist",
    "agonist": "Agonist",
    "partial agonist": "Partial agonist",
    "inverse agonist": "Inverse agonist",
    "antagonist": "Antagonist",
    "inhibition": "Antagonist",
    "activation": "Agonist",
    "positive": "Positive allosteric modulator",
    "negative": "Negative allosteric modulator",
}
ACTION_FROM_TYPE = {
    "agonist": "Agonist",
    "antagonist": "Antagonist",
    "inhibitor": "Antagonist",
    "activator": "Agonist",
    "allosteric modulator": "Allosteric modulator",
    "channel blocker": "Antagonist",
}

ASSAY_FROM_UNITS = {
    "pki": "Ki",
    "pic50": "IC50",
    "pec50": "EC50",
    "pkd": "Kd",
    "pa2": "pA2",
    "pkb": "Other",
}


PINNED = ETL_DIR / "pinned" / "gtopdb-snapshot-20260813.json.gz"


class GtopdbUnavailable(Exception):
    """The download did not return a GtoPdb CSV (e.g. a login page)."""


def looks_like_csv(data: bytes) -> bool:
    head = data[:400].decode("utf-8-sig", "replace").lstrip()
    return head.startswith('"# GtoPdb') or head.startswith('"Target"') or head.startswith('"Ligand ID"')


def download(url: str, dest: Path) -> Path:
    """Fetch a GtoPdb CSV. Never accept anything that is not the CSV: the server
    answers some clients with an HTML login page and HTTP 200/401."""
    if dest.exists() and dest.stat().st_size > 100_000 and looks_like_csv(dest.read_bytes()[:400]):
        return dest
    print(f"· downloading {dest.name}")
    try:
        with httpx.Client(timeout=600, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": USER_AGENT})
    except Exception as exc:  # noqa: BLE001
        raise GtopdbUnavailable(f"{url}: {exc}") from exc
    if resp.status_code != 200 or not looks_like_csv(resp.content):
        raise GtopdbUnavailable(f"{url}: HTTP {resp.status_code}, not a GtoPdb CSV")
    dest.write_bytes(resp.content)
    return dest


def banner(path: Path) -> str | None:
    with path.open(encoding="utf-8-sig") as fh:
        first = fh.readline().strip()
    return first.strip('"') if first.startswith('"# GtoPdb') else None


def read_gtopdb_csv(path: Path) -> list[dict]:
    """GtoPdb CSVs put a version banner on line 1 and the header on line 2."""
    with path.open(newline="", encoding="utf-8-sig") as fh:
        first = fh.readline()
        if not first.startswith('"# GtoPdb'):
            fh.seek(0)
        return list(csv.DictReader(fh))


def classify_action(type_: str, action: str) -> str:
    a = (action or "").strip().lower()
    t = (type_ or "").strip().lower()
    if a in ACTION_FROM_ACTION:
        # "Positive"/"Negative" only mean allosteric in an allosteric context.
        if a in ("positive", "negative") and "allosteric" not in t:
            return "Agonist" if a == "positive" else "Antagonist"
        return ACTION_FROM_ACTION[a]
    if t in ACTION_FROM_TYPE:
        return ACTION_FROM_TYPE[t]
    return "Unknown"


def to_float(value: str | None) -> float | None:
    if not value or value in ("-", ""):
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_ligand_catalog() -> dict[str, dict]:
    path = download(LIGANDS_URL, BULK / "ligands.csv")
    rows = read_gtopdb_csv(path)
    catalog: dict[str, dict] = {}
    for row in rows:
        lid = (row.get("Ligand ID") or "").strip()
        if not lid:
            continue
        catalog[lid] = {
            "_id": f"gtopdb:{lid}",
            "name": (row.get("Name") or "").strip(),
            "smiles": (row.get("SMILES") or "").strip() or None,
            "inchiKey": (row.get("InChIKey") or "").strip() or None,
            "chemblId": (row.get("ChEMBL ID") or "").strip() or None,
            "pubchemCid": (row.get("PubChem CID") or "").strip() or None,
            "gtopdbId": lid,
            "ligandClass": (row.get("Type") or "").strip() or None,
            # GtoPdb writes "yes"/"" in these flag columns, not true/false.
            "isApprovedDrug": (row.get("Approved") or "").strip().lower() == "yes",
            "isWithdrawn": (row.get("Withdrawn") or "").strip().lower() == "yes",
            "synonyms": [s for s in (row.get("Synonyms") or "").split("|") if s][:8],
            "innName": (row.get("INN") or "").strip() or None,
            "source": "GtoPdb",
        }
    print(f"  ligand catalog: {len(catalog)} entries")
    return catalog


def parse_live(receptors: list[dict]) -> tuple[list[dict], list[dict], dict]:
    """Download and parse the current GtoPdb release."""
    by_uniprot = {r["uniprot"]: r for r in receptors if r.get("uniprot")}
    for r in receptors:  # GtoPdb may list the isoform accession GPCRdb uses
        if r.get("uniprotIsoform"):
            by_uniprot[r["uniprotIsoform"]] = r
    lig_path = download(LIGANDS_URL, BULK / "ligands.csv")
    int_path = download(INTERACTIONS_URL, BULK / "interactions.csv")
    catalog = load_ligand_catalog()
    rows = read_gtopdb_csv(int_path)
    print(f"  {len(rows)} interaction records")

    interactions: list[dict] = []
    used: dict[str, dict] = {}
    for idx, row in enumerate(rows):
        if (row.get("Target Species") or "").strip() != "Human":
            continue
        receptor = None
        for acc in (row.get("Target UniProt ID") or "").split("|"):
            if acc.strip() in by_uniprot:
                receptor = by_uniprot[acc.strip()]
                break
        if receptor is None:
            continue
        lid = (row.get("Ligand ID") or "").strip()
        ligand = catalog.get(lid)
        ligand_name = strip_html(
            (row.get("Ligand") or "").strip() or (ligand["name"] if ligand else "")
        )
        if not ligand_name or not ligand:
            continue
        units = (row.get("Affinity Units") or "").strip().lower()
        p_value = to_float(row.get("Affinity Median"))
        value_nm = round(10 ** (9 - p_value), 4) if p_value is not None else None
        pmid = (row.get("PubMed ID") or "").strip() or None
        rid = receptor["_id"]
        digest = hashlib.sha1(
            f"{idx}|{rid}|{lid}|{units}|{p_value}|{pmid}".encode()
        ).hexdigest()[:20]
        interactions.append(
            {
                "_id": digest,
                "receptorId": rid,
                "receptorUniprot": receptor["uniprot"],
                "receptorGene": receptor["gene"],
                "ligandId": ligand["_id"],
                "ligandName": ligand_name,
                "ligandType": (row.get("Ligand Type") or "").strip() or None,
                "action": classify_action(row.get("Type", ""), row.get("Action", "")),
                "actionRaw": (row.get("Action") or "").strip() or None,
                "typeRaw": (row.get("Type") or "").strip() or None,
                "assayType": ASSAY_FROM_UNITS.get(units, "Other"),
                "valueNm": value_nm,
                "pValue": round(p_value, 2) if p_value is not None else None,
                "relation": (row.get("Original Affinity Relation") or "").strip() or "=",
                "assayDescription": (row.get("Assay Description") or "").strip()[:400] or None,
                "textRules": text_rules((row.get("Assay Description") or "").strip()),
                "isEndogenous": (row.get("Endogenous") or "").lower() == "true",
                "isPrimaryTarget": (row.get("Primary Target") or "").lower() == "true",
                "isApprovedDrug": (row.get("Approved") or "").lower() == "true",
                "selectivity": (row.get("Selectivity") or "").strip() or None,
                "gtopdbTargetId": (row.get("Target ID") or "").strip() or None,
                "referencePmid": pmid,
                "source": "GtoPdb",
            }
        )
        used[ligand["_id"]] = ligand
    info = {
        "mode": "live download",
        "version": banner(int_path),
        "retrievedAt": RETRIEVED,
        "files": [INTERACTIONS_URL, LIGANDS_URL],
    }
    return interactions, list(used.values()), info


def load_pinned(receptors: list[dict]) -> tuple[list[dict], list[dict], dict]:
    """The last GtoPdb data Helix7 could download, kept in the repository."""
    raw = gzip.decompress(PINNED.read_bytes())
    snap = json.loads(raw)
    # Join on the UniProt accession: GPCRdb renamed entries after the snapshot
    # was taken (crfr1_human -> crhr1_human), the accession did not change.
    by_uniprot = {r["uniprot"]: r for r in receptors if r.get("uniprot")}
    interactions = []
    for i in snap["interactions"]:
        rec = by_uniprot.get((i.get("receptorUniprot") or "").split("-")[0])
        if rec is None:
            continue
        i = dict(i, receptorId=rec["_id"], receptorUniprot=rec["uniprot"], receptorGene=rec["gene"])
        interactions.append(i)
    used = {i["ligandId"] for i in interactions}
    ligands = [l for l in snap["ligands"] if l["_id"] in used]
    info = {
        "mode": "pinned snapshot",
        "version": "not recorded (files downloaded no later than 2026-08-13)",
        "retrievedAt": snap["retrievedNoLaterThan"],
        "file": f"etl/pinned/{PINNED.name}",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "sha256Of": "the decompressed content of the file, not the .gz file itself",
        "droppedForUnknownReceptor": len(snap["interactions"]) - len(interactions),
    }
    return interactions, ligands, info


def main() -> None:
    print("=== Helix7 ETL stage 3: Guide to Pharmacology ===")
    receptors = read_out("receptors.json")
    try:
        interactions, ligands, info = parse_live(receptors)
    except GtopdbUnavailable as exc:
        print(f"  ! GtoPdb download unavailable: {exc}")
        print(f"  ! using the pinned snapshot {PINNED.name} instead")
        interactions, ligands, info = load_pinned(receptors)
        info["liveDownloadError"] = str(exc)

    if not interactions:
        raise SystemExit("GtoPdb stage produced no interactions; refusing to continue")

    print(f"\n{len(interactions)} human-GPCR interactions, {len(ligands)} distinct ligands")
    print(f"  {sum(1 for b in interactions if b['valueNm'] is not None)} with a quantitative affinity")
    print(f"  {sum(1 for b in interactions if b['referencePmid'])} with a PubMed reference")
    record_source("GtoPdb", **info, interactions=len(interactions), ligands=len(ligands))
    write_out("src_gtopdb.json", {"ligands": ligands, "interactions": interactions})


if __name__ == "__main__":
    main()
