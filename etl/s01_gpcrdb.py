"""Stage 1 — GPCRdb: the receptor spine.

Pulls every human GPCR across all classes, its position in the classification
hierarchy, its sequence, and every experimental structure solved for it.
This stage defines the _id space (`entry_name`) that all later stages join on.

Source: https://gpcrdb.org/services/  (cite Kooistra et al., NAR 2021)
"""

from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict

from common import fetch_json, record_report, record_source, strip_html, write_out

BASE = "https://gpcrdb.org/services"
SPECIES = "Homo sapiens"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

# GPCRdb class slug -> (short code, GRAFS grouping). Classes are discovered from
# the live tree (children of the root that hold human receptors); a class that is
# not listed here is loaded as code "Other" and reported, never dropped.
CLASS_MAP: dict[str, tuple[str, str]] = {
    "001": ("A", "Rhodopsin"),
    "002": ("B1", "Secretin"),
    "003": ("B2", "Adhesion"),
    "004": ("C", "Glutamate"),
    "005": ("D1", "Other"),
    "006": ("F", "Frizzled"),
    "007": ("O1", "Olfactory"),
    "008": ("O2", "Olfactory"),
    "009": ("T2", "Taste2"),
    "010": ("V1", "Other"),
    "011": ("Other", "Other"),
}
# Top-level nodes of the GPCRdb tree that are not receptor classes.
NOT_RECEPTOR_CLASSES = {"100", "200", "300"}

# GPCRdb marks orphan receptors by placing them under a family node with this
# name (matched by name: the slugs moved between GPCRdb releases).
ORPHAN_NODE_NAME = "Orphan receptors"

PROVENANCE = {
    "source": "GPCRdb",
    "url": "https://gpcrdb.org",
    "licence": "CC BY 4.0 — cite Kooistra et al. Nucleic Acids Res 2021",
    "retrievedAt": RETRIEVED,
}


# AlphaFold DB file version. v4 files were withdrawn (HTTP 404, checked
# 2026-12-15); the viewer also asks the AlphaFold API if this URL fails.
ALPHAFOLD_VERSION = 6


def load_family_tree() -> dict[str, dict]:
    """slug -> {slug, name, parent_slug} for all 1000+ classification nodes."""
    print("· fetching classification hierarchy")
    raw = fetch_json(f"{BASE}/proteinfamily/") or []
    nodes: dict[str, dict] = {}
    for node in raw:
        nodes[node["slug"]] = {
            "slug": node["slug"],
            "name": strip_html(node["name"]),
            "nameHtml": node["name"],
            "parent": (node.get("parent") or {}).get("slug"),
        }
    print(f"  {len(nodes)} family nodes")
    return nodes


def lineage_for(slug: str, nodes: dict[str, dict]) -> list[dict]:
    """Ancestry from the top-level class down to this node."""
    chain: list[dict] = []
    cur = slug
    seen = set()
    while cur and cur in nodes and cur not in seen and cur != "000":
        seen.add(cur)
        chain.append({"slug": cur, "name": nodes[cur]["name"]})
        cur = nodes[cur].get("parent")
    return list(reversed(chain))


def load_structures() -> dict[str, list[dict]]:
    """All GPCR structures, grouped by receptor entry_name."""
    print("· fetching structures")
    raw = fetch_json(f"{BASE}/structure/") or []
    by_protein: dict[str, list[dict]] = defaultdict(list)
    for s in raw:
        entry = s.get("protein")
        if not entry or s.get("species") != SPECIES:
            continue
        ligands = []
        for lig in s.get("ligands") or []:
            ligands.append(
                {
                    "name": strip_html(lig.get("name")),
                    "type": lig.get("type"),
                    "function": lig.get("function"),
                    "pdbChemId": lig.get("PDB"),
                    "smiles": lig.get("SMILES"),
                }
            )
        by_protein[entry].append(
            {
                "pdbId": s.get("pdb_code"),
                "method": s.get("type"),
                "resolutionA": s.get("resolution"),
                "state": s.get("state"),
                "publicationDate": s.get("publication_date"),
                "publicationUrl": s.get("publication"),
                "source": "GPCRdb",
                "preferredChain": s.get("preferred_chain"),
                "ligands": ligands,
            }
        )
    for entries in by_protein.values():
        # Best resolution first; cryo-EM entries with null resolution sort last.
        entries.sort(key=lambda x: (x["resolutionA"] is None, x["resolutionA"] or 99))
    print(f"  {len(raw)} structures across {len(by_protein)} receptors")
    return by_protein


def load_receptors(nodes: dict[str, dict]) -> list[dict]:
    """Human receptors of every class, each with the slug of its family node.

    The receptor list no longer carries a family slug (only the family name),
    so receptors are fetched family by family: the third-level nodes of the
    tree. A class whose receptors sit directly under it is fetched as a whole.
    """
    receptors: list[dict] = []
    class_slugs = sorted(
        slug for slug, n in nodes.items()
        if n.get("parent") == "000" and slug not in NOT_RECEPTOR_CLASSES
    )
    children: dict[str, list[str]] = defaultdict(list)
    for slug, n in nodes.items():
        if n.get("parent"):
            children[n["parent"]].append(slug)

    for class_slug in class_slugs:
        whole = fetch_json(f"{BASE}/proteinfamily/proteins/{class_slug}/{SPECIES}/") or []
        label = nodes.get(class_slug, {}).get("name", class_slug)
        print(f"· class {class_slug} ({label}): {len(whole)} human receptors")
        if not whole:
            continue
        if class_slug not in CLASS_MAP:
            print(f"  ! class {class_slug} ({label}) is not in CLASS_MAP; loaded as 'Other'")
        placed: dict[str, str] = {}
        families = [s for lt in children[class_slug] for s in children[lt]]
        for fam in sorted(families):
            for p in fetch_json(f"{BASE}/proteinfamily/proteins/{fam}/{SPECIES}/") or []:
                placed[p["entry_name"]] = fam
        for p in whole:
            p["_class_slug"] = class_slug
            fam = placed.get(p["entry_name"])
            leaf = None
            if fam:
                # the receptor's own node is the child of its family with its name
                leaf = next(
                    (c for c in children[fam] if nodes[c]["nameHtml"] == p.get("name")), None
                )
            p["_family_slug"] = leaf or fam or class_slug
            p["_placed"] = bool(fam)
        unplaced = [p["entry_name"] for p in whole if not p["_placed"]]
        if unplaced:
            print(f"  ! {len(unplaced)} receptors not found under any family node: {unplaced[:8]}")
        receptors.extend(whole)
    return receptors


def build_documents() -> list[dict]:
    nodes = load_family_tree()
    structures = load_structures()
    raw_receptors = load_receptors(nodes)

    docs: list[dict] = []
    seen: set[str] = set()

    for p in raw_receptors:
        entry = p.get("entry_name")
        if not entry or entry in seen:
            continue
        seen.add(entry)

        class_slug = p["_class_slug"]
        code, grafs = CLASS_MAP.get(class_slug, ("Other", "Other"))
        family_slug = p["_family_slug"]
        lineage = lineage_for(family_slug, nodes)

        # lineage[0] is the class; [1] ligand type; [2] family; [3] the receptor node.
        def level(i: int) -> dict | None:
            return lineage[i] if len(lineage) > i else None

        ligand_type = level(1)
        family = level(2)

        is_orphan = any(node["name"] == ORPHAN_NODE_NAME for node in lineage)

        genes = p.get("genes") or []
        gene = genes[0] if genes else entry.split("_")[0].upper()
        # GPCRdb gives an isoform accession for some receptors (P34998-2). Other
        # databases key on the canonical accession, so cross-references use that.
        accession_raw = p.get("accession") or ""
        uniprot = accession_raw.split("-")[0]
        sequence = p.get("sequence") or ""
        struct_list = structures.get(entry, [])

        docs.append(
            {
                "_id": entry,
                "entryName": entry,
                "gene": gene,
                "geneSynonyms": genes[1:],
                "uniprot": uniprot,
                "uniprotIsoform": accession_raw if accession_raw != uniprot else None,
                "numberingScheme": p.get("residue_numbering_scheme"),
                "name": strip_html(p.get("name")),
                "nameHtml": p.get("name") or "",
                "sequence": sequence,
                "seqLength": len(sequence),
                "classification": {
                    "classSlug": class_slug,
                    "class": nodes.get(class_slug, {}).get("name", ""),
                    "classCode": code,
                    "grafs": grafs,
                    "ligandTypeSlug": ligand_type["slug"] if ligand_type else None,
                    "ligandType": ligand_type["name"] if ligand_type else None,
                    "familySlug": family["slug"] if family else None,
                    "family": family["name"] if family else None,
                    "slug": family_slug,
                    "lineage": lineage,
                },
                "isOlfactory": code in ("O1", "O2"),
                "isSensory": code in ("O1", "O2", "T2", "V1"),
                "isOrphan": is_orphan,
                "structures": struct_list,
                "structureCount": len(struct_list),
                "hasExperimentalStructure": bool(struct_list),
                "alphafoldUrl": (
                    f"https://alphafold.ebi.ac.uk/files/AF-{uniprot}-F1-model_v{ALPHAFOLD_VERSION}.cif"
                    if uniprot
                    else None
                ),
                "gProteinCoupling": [],
                "expression": [],
                "organSystems": [],
                "diseases": [],
                "mutations": [],
                "keyReferences": [],
                "provenance": [PROVENANCE],
                "updatedAt": RETRIEVED,
            }
        )

    return docs


def main() -> None:
    print("=== Helix7 ETL stage 1: GPCRdb ===")
    docs = build_documents()

    olfactory = sum(1 for d in docs if d["isOlfactory"])
    with_struct = sum(1 for d in docs if d["hasExperimentalStructure"])
    print(
        f"\n{len(docs)} human receptors "
        f"({len(docs) - olfactory} non-olfactory, {olfactory} olfactory); "
        f"{with_struct} have an experimental structure"
    )
    record_source(
        "GPCRdb", version="not exposed by the REST API", retrievedAt=RETRIEVED,
        endpoint=BASE,
    )
    record_report(
        "gpcrdb",
        {
            "receptors": len(docs),
            "byClass": dict(sorted(Counter(d["classification"]["classCode"] for d in docs).items())),
            "orphans": sum(1 for d in docs if d["isOrphan"]),
            "isoformAccessions": {d["gene"]: d["uniprotIsoform"] for d in docs if d["uniprotIsoform"]},
            "withoutFamilyNode": sorted(d["gene"] for d in docs if d["classification"]["slug"] == d["classification"]["classSlug"]),
            "structures": sum(d["structureCount"] for d in docs),
            "receptorsWithStructure": with_struct,
        },
    )
    write_out("receptors.json", docs)


if __name__ == "__main__":
    main()
