"""Stage 7 — ChEMBL: quantitative activities, read from one pinned ChEMBL release.

Reads a local MySQL/MariaDB load of a ChEMBL release (HELIX7_CHEMBL_DB) rather
than the web API, so that a build names exactly one release and every record
keeps its ChEMBL activity, assay and document identifiers.

What is kept, in order (each rule's row count is written to the manifest):

  1. target      the receptor's UniProt accession maps to exactly one ChEMBL
                 target of type SINGLE PROTEIN, organism Homo sapiens;
  2. type        standard_type in Ki, Kd, IC50, EC50, AC50 (shown as EC50), Kb,
                 Potency (the last two shown as "Other");
  3. exact       standard_relation "=" and a pChEMBL value (ChEMBL computes one
                 only for nM values without a validity warning);
  4. direct      assay confidence score 9 (the assayed protein IS the target);
                 score 8 means a homologous protein — usually another species —
                 was assayed, so those rows are not human measurements;
  5. wild type   no assay variant (mutant receptors are not the receptor);
  6. validity    no data_validity_comment other than "Manually validated";
  7. first report  potential_duplicate = 0 (ChEMBL's flag for a value repeated
                 from an earlier document);
  8. measured    the value is not an assay constant: see `shared_value_groups`.

Salts are folded onto the parent molecule (molecule_hierarchy), as the ChEMBL
interface does. Nothing about a compound's action is inferred from free text:
the action is ChEMBL's own `action_type` on the activity, or its curated
drug mechanism for that target, or absent.

Output: out/src_chembl.json  (molecules, measurements, mechanisms)
        out/chembl_withheld.tsv (every dropped row id with the rule that dropped it)

Source: https://www.ebi.ac.uk/chembl/  (CC BY-SA 3.0)
"""

from __future__ import annotations

import csv
import datetime as dt
from collections import Counter, defaultdict

from rules import text_rules
from common import (
    CHEMBL_DATABASE,
    OUT_DIR,
    get_chembl_db,
    read_out,
    record_report,
    record_source,
    write_out,
)

RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

# Standardized potency types we keep, mapped to Helix7 assay types.
ASSAY_FROM_TYPE = {
    "Ki": "Ki",
    "IC50": "IC50",
    "EC50": "EC50",
    "Kd": "Kd",
    "AC50": "EC50",
    "Kb": "Other",
    "Potency": "Other",
}

# A value is treated as an assay constant, not a measurement, when at least
# SHARED_MIN_MOLECULES distinct molecules in one assay carry the identical
# standard value and they make up at least SHARED_MIN_FRACTION of the molecules
# measured in that assay (same standard type); or when at least
# SHARED_SMALL_MIN molecules do and they are SHARED_SMALL_FRACTION of the assay.
# Thresholds were chosen from the tabulation in revision/scripts/a2_shared_values.py.
SHARED_MIN_MOLECULES = 5
SHARED_MIN_FRACTION = 0.25
SHARED_SMALL_MIN = 3
SHARED_SMALL_FRACTION = 0.5

# ChEMBL action_type -> Helix7 action vocabulary. Anything else keeps ChEMBL's
# own term (capitalised) so no label is invented.
ACTION_MAP = {
    "AGONIST": "Agonist",
    "PARTIAL AGONIST": "Partial agonist",
    "ANTAGONIST": "Antagonist",
    "INVERSE AGONIST": "Inverse agonist",
    "POSITIVE ALLOSTERIC MODULATOR": "Positive allosteric modulator",
    "NEGATIVE ALLOSTERIC MODULATOR": "Negative allosteric modulator",
}

ACTIVITY_SQL = """
SELECT a.activity_id, ass.tid, ass.chembl_id, d.chembl_id, md.chembl_id,
       pmd.chembl_id, a.standard_type, a.standard_relation, a.standard_value,
       a.standard_units, a.pchembl_value, a.data_validity_comment,
       a.potential_duplicate, a.action_type, ass.assay_type, ass.assay_organism,
       ass.confidence_score, ass.assay_cell_type, ass.assay_tissue,
       ass.variant_id, d.doc_type, d.pubmed_id, d.doi, d.year, d.patent_id,
       src.src_short_name, ass.description
FROM assays ass
JOIN activities a ON a.assay_id = ass.assay_id
JOIN docs d ON d.doc_id = a.doc_id
JOIN source src ON src.src_id = a.src_id
JOIN molecule_dictionary md ON md.molregno = a.molregno
LEFT JOIN molecule_hierarchy mh ON mh.molregno = a.molregno
LEFT JOIN molecule_dictionary pmd ON pmd.molregno = mh.parent_molregno
WHERE ass.tid IN ({tids})
  AND a.standard_type IN ({types})
  AND a.standard_value IS NOT NULL
"""
ACTIVITY_COLS = [
    "activity_id", "tid", "assay", "doc", "molecule", "parent", "stype",
    "relation", "value", "units", "pchembl", "validity", "dup", "action_type",
    "assay_type", "organism", "confidence", "cell", "tissue", "variant",
    "doc_type", "pmid", "doi", "year", "patent", "src", "description",
]


def action_label(raw: str | None) -> str | None:
    if not raw:
        return None
    return ACTION_MAP.get(raw.upper(), raw.capitalize())


def in_list(values) -> str:
    return ",".join("'" + str(v).replace("'", "") + "'" for v in values)


def resolve_targets(cur, receptors: list[dict]) -> tuple[dict, dict, dict]:
    """accession -> single-protein human target; plus every target (any type)
    that contains the accession, for drug mechanisms; plus a mapping report."""
    accessions = [r["uniprot"] for r in receptors if r.get("uniprot")]
    cur.execute(
        "SELECT cs.accession, td.tid, td.chembl_id, td.target_type, td.organism, td.pref_name "
        "FROM component_sequences cs "
        "JOIN target_components tc ON tc.component_id = cs.component_id "
        "JOIN target_dictionary td ON td.tid = tc.tid "
        f"WHERE cs.accession IN ({in_list(accessions)})"
    )
    single: dict[str, list[tuple]] = defaultdict(list)
    any_target: dict[str, list[tuple]] = defaultdict(list)
    for acc, tid, chembl_id, ttype, organism, name in cur.fetchall():
        any_target[acc].append((tid, chembl_id, ttype, name))
        if ttype == "SINGLE PROTEIN" and organism == "Homo sapiens":
            single[acc].append((tid, chembl_id, name))
    report = {
        "accessions": len(accessions),
        "oneSingleProteinHumanTarget": sum(1 for a in accessions if len(single[a]) == 1),
        "ambiguous": sorted(a for a in accessions if len(single[a]) > 1),
        "absent": sum(1 for a in accessions if not single[a]),
        "absentNonOlfactory": sorted(
            r["gene"] for r in receptors
            if r.get("uniprot") and not single[r["uniprot"]] and not r["isOlfactory"]
        ),
        "policy": (
            "A receptor is linked to ChEMBL only when its UniProt accession is a "
            "component of exactly one SINGLE PROTEIN Homo sapiens target. Ambiguous "
            "accessions are not linked; absent ones carry no ChEMBL data."
        ),
    }
    resolved = {a: single[a][0] for a in accessions if len(single[a]) == 1}
    return resolved, any_target, report


def shared_value_groups(rows: list[dict]) -> set[tuple]:
    """(assay, standard type, value) groups that are an assay constant.

    The radioligand's own Kd, a patent's potency bin recorded as an exact
    value, or an "inactive" ceiling show up as one value carried by many
    molecules of an assay. A coincidence at the reported precision does not: it
    involves few molecules, or a small share of a large assay.
    """
    per_assay: dict[tuple, set] = defaultdict(set)
    per_value: dict[tuple, set] = defaultdict(set)
    for r in rows:
        per_assay[(r["assay"], r["stype"])].add(r["mol"])
        per_value[(r["assay"], r["stype"], r["value"])].add(r["mol"])
    flagged = set()
    for key, mols in per_value.items():
        n = len(mols)
        frac = n / len(per_assay[key[:2]])
        if (n >= SHARED_MIN_MOLECULES and frac >= SHARED_MIN_FRACTION) or (
            n >= SHARED_SMALL_MIN and frac >= SHARED_SMALL_FRACTION
        ):
            flagged.add(key)
    return flagged


def main() -> None:
    print("=== Helix7 ETL stage 7: ChEMBL (local release) ===")
    receptors = read_out("receptors.json")
    by_acc = {r["uniprot"]: r for r in receptors if r.get("uniprot")}

    conn = get_chembl_db()
    cur = conn.cursor()
    cur.execute("SELECT chembl_release, creation_date FROM chembl_release ORDER BY chembl_release_id DESC LIMIT 1")
    release, release_date = cur.fetchone()
    print(f"· ChEMBL release {release} ({release_date:%Y-%m-%d}) in schema {CHEMBL_DATABASE}")

    resolved, any_target, mapping = resolve_targets(cur, receptors)
    print(
        f"· {mapping['oneSingleProteinHumanTarget']} receptors map to one single-protein "
        f"human target; {len(mapping['ambiguous'])} ambiguous; {mapping['absent']} absent"
    )
    receptor_of_tid = {}
    for acc, (tid, chembl_id, _name) in resolved.items():
        receptor_of_tid[tid] = by_acc[acc]
        by_acc[acc]["chemblTargetId"] = chembl_id

    # ---- activities -------------------------------------------------------
    cur.execute(
        ACTIVITY_SQL.format(tids=in_list(receptor_of_tid), types=in_list(ASSAY_FROM_TYPE))
    )
    raw = [dict(zip(ACTIVITY_COLS, row)) for row in cur.fetchall()]
    print(f"· {len(raw)} activities of the kept types for those targets")

    dropped: Counter = Counter()
    withheld_rows: list[tuple] = []
    kept: list[dict] = []
    for r in raw:
        r["mol"] = r["parent"] or r["molecule"]
        reason = None
        if r["relation"] != "=" or r["pchembl"] is None:
            reason = "not an exact value with a pChEMBL"
        elif r["confidence"] != 9:
            reason = "homologous protein assayed (confidence score below 9)"
        elif r["variant"] is not None:
            reason = "mutant receptor (assay variant)"
        elif r["validity"] not in (None, "Manually validated"):
            reason = "ChEMBL data validity warning"
        elif r["dup"]:
            reason = "ChEMBL potential duplicate of an earlier report"
        if reason:
            dropped[reason] += 1
            withheld_rows.append((r["activity_id"], r["assay"], r["mol"], reason))
        else:
            r["value"] = float(r["value"])
            kept.append(r)

    flagged = shared_value_groups(kept)
    measured: list[dict] = []
    shared_assays = set()
    for r in kept:
        if (r["assay"], r["stype"], r["value"]) in flagged:
            dropped["value shared across molecules of one assay (assay constant)"] += 1
            shared_assays.add(r["assay"])
            withheld_rows.append(
                (r["activity_id"], r["assay"], r["mol"], "value shared across molecules of one assay")
            )
        else:
            measured.append(r)
    print(f"· kept {len(measured)} measurements; dropped:")
    for reason, n in dropped.most_common():
        print(f"    {n:>7}  {reason}")
    print(f"    shared-value rule: {len(flagged)} (assay, type, value) groups in {len(shared_assays)} assays")

    # ---- molecules --------------------------------------------------------
    mol_ids = sorted({r["mol"] for r in measured})
    molecules: dict[str, dict] = {}
    for i in range(0, len(mol_ids), 2000):
        chunk = mol_ids[i : i + 2000]
        cur.execute(
            "SELECT md.chembl_id, md.pref_name, md.max_phase, md.molecule_type, "
            "md.withdrawn_flag, cs.standard_inchi_key, cs.canonical_smiles "
            "FROM molecule_dictionary md "
            "LEFT JOIN compound_structures cs ON cs.molregno = md.molregno "
            f"WHERE md.chembl_id IN ({in_list(chunk)})"
        )
        for cid, name, phase, mtype, withdrawn, ikey, smiles in cur.fetchall():
            molecules[cid] = {
                "key": f"chembl:{cid}",
                "chemblId": cid,
                "name": name or cid,
                "hasName": bool(name),
                "maxPhase": float(phase) if phase is not None else None,
                "moleculeType": mtype,
                "isWithdrawn": bool(withdrawn),
                "inchiKey": ikey,
                "smiles": smiles,
                "synonyms": [],
                "source": "ChEMBL",
            }
        cur.execute(
            "SELECT md.chembl_id, ms.synonyms FROM molecule_synonyms ms "
            "JOIN molecule_dictionary md ON md.molregno = ms.molregno "
            f"WHERE md.chembl_id IN ({in_list(chunk)})"
        )
        for cid, syn in cur.fetchall():
            if syn and syn not in molecules[cid]["synonyms"]:
                molecules[cid]["synonyms"].append(syn)
    print(f"· {len(molecules)} parent molecules; {sum(1 for m in molecules.values() if m['inchiKey'])} with an InChIKey")

    # ---- curated drug mechanisms (any target type containing the accession) -
    tid_to_receptors: dict[int, list[str]] = defaultdict(list)
    for acc, targets in any_target.items():
        for tid, _cid, _ttype, _name in targets:
            tid_to_receptors[tid].append(by_acc[acc]["_id"])
    cur.execute(
        "SELECT dm.mec_id, COALESCE(pmd.chembl_id, md.chembl_id), COALESCE(pmd.pref_name, md.pref_name), "
        "COALESCE(pmd.max_phase, md.max_phase), td.tid, td.chembl_id, td.target_type, "
        "dm.action_type, dm.mechanism_of_action, cs.standard_inchi_key "
        "FROM drug_mechanism dm "
        "JOIN molecule_dictionary md ON md.molregno = dm.molregno "
        "LEFT JOIN molecule_hierarchy mh ON mh.molregno = dm.molregno "
        "LEFT JOIN molecule_dictionary pmd ON pmd.molregno = mh.parent_molregno "
        "LEFT JOIN compound_structures cs ON cs.molregno = COALESCE(mh.parent_molregno, dm.molregno) "
        "JOIN target_dictionary td ON td.tid = dm.tid "
        f"WHERE dm.tid IN ({in_list(tid_to_receptors)})"
    )
    mechanisms = []
    for mec_id, mol, name, phase, tid, target, ttype, atype, moa, ikey in cur.fetchall():
        for rid in tid_to_receptors[tid]:
            mechanisms.append(
                {
                    "mecId": mec_id,
                    "receptorId": rid,
                    "chemblId": mol,
                    "name": name,
                    "inchiKey": ikey,
                    "maxPhase": float(phase) if phase is not None else None,
                    "targetChemblId": target,
                    "targetType": ttype,
                    "actionRaw": atype,
                    "action": action_label(atype),
                    "mechanism": moa,
                }
            )
    print(f"· {len(mechanisms)} curated drug-mechanism rows across {len({m['receptorId'] for m in mechanisms})} receptors")

    # ---- normalized measurements -------------------------------------------
    out_rows = []
    for r in measured:
        rec = receptor_of_tid[r["tid"]]
        desc = (r["description"] or "").strip()
        out_rows.append(
            {
                "id": f"chembl:{r['activity_id']}",
                "source": "ChEMBL",
                "receptorId": rec["_id"],
                "ligandKey": f"chembl:{r['mol']}",
                "testedForm": r["molecule"] if r["molecule"] != r["mol"] else None,
                "assayType": ASSAY_FROM_TYPE[r["stype"]],
                "typeRaw": r["stype"],
                "relation": "=",
                "valueNm": round(r["value"], 6),
                "pValue": float(r["pchembl"]),
                "actionRaw": r["action_type"],
                "action": action_label(r["action_type"]),
                "species": r["organism"],
                # ChEMBL writes "(unknown origin)" when the paper does not say
                # where the protein came from; the species is then the curator's
                # target assignment, not a statement of the source.
                "speciesStated": "unknown origin" not in desc.lower(),
                "assayFormat": r["assay_type"],
                "cellType": r["cell"],
                "tissue": r["tissue"],
                "assayDescription": desc[:600] or None,
                "textRules": text_rules(desc),
                "assayId": r["assay"],
                "docId": r["doc"],
                "docType": r["doc_type"],
                "chemblSource": r["src"],
                "pmid": str(r["pmid"]) if r["pmid"] else None,
                "doi": r["doi"],
                "patentId": r["patent"],
                "year": int(r["year"]) if r["year"] else None,
            }
        )
    conn.close()

    with (OUT_DIR / "chembl_withheld.tsv").open("w", newline="") as fh:
        w = csv.writer(fh, delimiter="\t")
        w.writerow(["activity_id", "assay_chembl_id", "molecule_chembl_id", "rule"])
        w.writerows(withheld_rows)

    record_source(
        "ChEMBL", version=release, releaseDate=f"{release_date:%Y-%m-%d}",
        mode=f"local database {CHEMBL_DATABASE}", retrievedAt=RETRIEVED,
    )
    raw_per = Counter(receptor_of_tid[r["tid"]]["gene"] for r in raw)
    kept_per = Counter(receptor_of_tid[r["tid"]]["gene"] for r in measured)
    emptied = {g: n for g, n in sorted(raw_per.items()) if not kept_per.get(g)}
    record_report("chemblMapping", mapping)
    record_report(
        "chemblFilter",
        {
            "activitiesOfKeptTypes": len(raw),
            "kept": len(measured),
            "dropped": dict(dropped),
            "targetsWithActivities": len(raw_per),
            "targetsWithKeptMeasurement": len(kept_per),
            # receptor gene -> number of ChEMBL activities, none of which passed the filters
            "targetsWithActivitiesButNoKeptMeasurement": emptied,
            "sharedValueRule": {
                "minMolecules": SHARED_MIN_MOLECULES,
                "minFraction": SHARED_MIN_FRACTION,
                "smallMin": SHARED_SMALL_MIN,
                "smallFraction": SHARED_SMALL_FRACTION,
                "groups": len(flagged),
                "assays": len(shared_assays),
            },
        },
    )
    write_out("receptors.json", receptors)
    write_out(
        "src_chembl.json",
        {"molecules": list(molecules.values()), "measurements": out_rows, "mechanisms": mechanisms},
    )


if __name__ == "__main__":
    main()
