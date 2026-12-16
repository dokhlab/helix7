"""E: audit of every data class in one build.

Usage: python3 -I e_audit.py <etl/out dir> <output dir>
Reads receptors.json, ligands.json, bioactivities.json, references.json,
variants.json (if present), measurements.jsonl.gz and manifest.json. No network.
Writes e_audit.json, e_audit.md and the lists behind every non-zero finding.

"Referenced" means the datapoint carries a publication (PMID, DOI or patent) or
the identifier of the source record it was read from. "Unreferenced" has
neither. "Withheld" was removed by a stated rule and is counted in the manifest.
"""
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
load = lambda name: json.load(open(src / name))  # noqa: E731
receptors, ligands, acts = load("receptors.json"), load("ligands.json"), load("bioactivities.json")
refs = load("references.json") if (src / "references.json").exists() else []
variants = load("variants.json") if (src / "variants.json").exists() else None
manifest = load("manifest.json")
rep = manifest["reports"]
classes, lists = [], {}


def row(name, total, referenced, unreferenced, withheld, note):
    classes.append({"class": name, "total": total, "referenced": referenced,
                    "unreferenced": unreferenced, "withheld": withheld, "basis": note})


# --- receptors and their annotations -----------------------------------------
n = len(receptors)
row("Receptors (GPCRdb entry + UniProt accession)", n, sum(1 for r in receptors if r.get("uniprot")),
    sum(1 for r in receptors if not r.get("uniprot")), 0, "GPCRdb entry name; UniProt accession")
row("Classification (class, family)", n, sum(1 for r in receptors if r["classification"].get("slug")),
    sum(1 for r in receptors if not r["classification"].get("slug")), 0, "GPCRdb family slug")
row("Orphan flag", sum(1 for r in receptors if r.get("isOrphan")), sum(1 for r in receptors if r.get("isOrphan")), 0, 0,
    "GPCRdb family node named 'Orphan receptors' in the receptor's lineage")
structs = [(r, s) for r in receptors for s in r.get("structures") or []]
ok = [1 for _, s in structs if (s.get("rcsbStatus") or "").startswith("at RCSB, mapped")]
lists["structures_not_mapped_or_not_found.tsv"] = [
    f"{r['gene']}\t{s['pdbId']}\t{s.get('rcsbStatus')}" for r, s in structs if not (s.get("rcsbStatus") or "").startswith("at RCSB, mapped")]
row("Experimental structures (GPCRdb list)", len(structs), len(ok), len(structs) - len(ok), 0,
    "PDB id; referenced = the id resolves at RCSB and RCSB maps it to the receptor's UniProt accession")
other = sum(len(r.get("otherPdbEntries") or []) for r in receptors)
row("Further PDB entries mapped by RCSB, not in GPCRdb", other, other, 0, 0, "PDB id; listed, not counted as structures")
expr = sum(len(r.get("expression") or []) for r in receptors)
row("Tissue RNA expression values", expr, sum(len(r.get("expression") or []) for r in receptors if r.get("ensemblId")),
    sum(len(r.get("expression") or []) for r in receptors if not r.get("ensemblId")), 0, "HPA file + Ensembl gene id")
sc = sum(len(r.get("singleCell") or []) for r in receptors)
row("Single-cell-type RNA expression values", sc, sum(len(r.get("singleCell") or []) for r in receptors if r.get("ensemblId")),
    sum(len(r.get("singleCell") or []) for r in receptors if not r.get("ensemblId")), 0, "HPA file + Ensembl gene id")
tissues = sorted({e["tissue"] for r in receptors for e in r.get("expression") or []})
coup = sum(len(r.get("gProteinCoupling") or []) for r in receptors)
cl = [c for r in receptors for c in r.get("gProteinCoupling") or []]
cref = sum(1 for c in cl if c.get("sourceUrl") or c.get("refs"))
row("G-protein coupling assignments (GtoPdb, read from the GproteinDb coupling table)", coup, cref, coup - cref, 0,
    "GtoPdb target page of the receptor (sourceUrl); referenced = the assignment carries that link or a paper")
ev = [e for r in receptors for e in r.get("couplingEvidence") or []]
eref = sum(1 for e in ev if e.get("refs"))
row("Laboratory coupling datasets (GproteinDb coupling table)", len(ev), eref, len(ev) - eref, 0,
    "the paper GproteinDb names for the dataset (DOI)")
dis = [(r, d) for r in receptors for d in r.get("diseases") or []]
row("Disease associations shown", len(dis), sum(1 for _, d in dis if d.get("diseaseId")),
    sum(1 for _, d in dis if not d.get("diseaseId")), 0, "Open Targets disease id + target Ensembl id")
lit = [r for r in receptors if r.get("devInterest")]
row("Literature counts", len(lit), sum(1 for r in lit if r["devInterest"]["raw"].get("literatureQuery")),
    sum(1 for r in lit if not r["devInterest"]["raw"].get("literatureQuery")), 0, "stored PubMed query per receptor")
if variants is not None:
    row("ClinVar variants", len(variants), sum(1 for v in variants if v.get("variationId")),
        sum(1 for v in variants if not v.get("variationId")), 0, "ClinVar VariationID")
    row("gnomAD allele frequencies", sum(1 for v in variants if v.get("gnomadAf") is not None),
        sum(1 for v in variants if v.get("gnomadAf") is not None and v.get("vcf")), 0, 0, "GRCh38 chrom-pos-ref-alt in gnomAD v4.1")

# --- pharmacology ------------------------------------------------------------
quant = [a for a in acts if a.get("valueNm") is not None]
qual = [a for a in acts if a.get("valueNm") is None]
kinds = Counter(a.get("referenceKind") for a in quant)
pub = sum(v for k, v in kinds.items() if k in ("PubMed", "DOI", "patent"))
withheld_meas = (sum(v for k, v in rep["chemblFilter"]["dropped"].items() if "shared" in k)
                 + sum(v for k, v in rep["pubchemFilter"]["dropped"].items() if "shared" in k))
row("Quantitative pharmacology records", len(quant), sum(1 for a in quant if a.get("referenceKind") in ("PubMed", "DOI", "patent") or a.get("sourceRecordId")),
    sum(1 for a in quant if not (a.get("referenceKind") in ("PubMed", "DOI", "patent") or a.get("sourceRecordId"))), rep["merge"].get("recordsWithheldNoReferenceNoSourceId", 0),
    f"by reference kind: {dict(kinds)}; {pub} carry a publication or patent")
row("Qualitative records (action or mechanism, no value)", len(qual),
    sum(1 for a in qual if a.get("referencePmids") or a.get("sourceRecordId")),
    sum(1 for a in qual if not (a.get("referencePmids") or a.get("sourceRecordId"))), 0, "PMID or source record id")
row("Source measurements withheld as assay constants", withheld_meas, 0, 0, withheld_meas,
    "identical value shared across molecules of one assay (rule in etl/s07_chembl.py, s08_pubchem.py)")
row("Compounds", len(ligands), sum(1 for l in ligands if l.get("gtopdbIds") or l.get("chemblIds") or l.get("pubchemCids")),
    sum(1 for l in ligands if not (l.get("gtopdbIds") or l.get("chemblIds") or l.get("pubchemCids"))), 0,
    "GtoPdb ligand id, ChEMBL id or PubChem CID")
annotated = [a for a in acts if a["action"] != "Not annotated"]
row("Action labels", len(annotated), sum(1 for a in annotated if a.get("actionSource")),
    sum(1 for a in annotated if not a.get("actionSource")), 0, "GtoPdb, ChEMBL mechanism or ChEMBL activity action_type")
row("PubMed references", len(refs), len(refs), 0, len(rep.get("references", {}).get("invalidPmids", [])),
    "every PMID resolved by NCBI esummary; unresolved ids removed and listed")

# --- approved flag: GtoPdb vs ChEMBL -------------------------------------------
both = [l for l in ligands if l.get("gtopdbApproved") is not None and l.get("chemblApproved") is not None]
dis_g = [l for l in both if l["gtopdbApproved"] and not l["chemblApproved"]]
dis_c = [l for l in both if l["chemblApproved"] and not l["gtopdbApproved"]]
lists["approved_flag_disagreements.tsv"] = (
    [f"{l['_id']}\t{l['name']}\tGtoPdb approved, ChEMBL max_phase {l.get('maxPhase')}" for l in dis_g]
    + [f"{l['_id']}\t{l['name']}\tChEMBL max_phase 4, GtoPdb not approved" for l in dis_c])
approved = {"compoundsInBothSources": len(both),
            "agreeApproved": sum(1 for l in both if l["gtopdbApproved"] and l["chemblApproved"]),
            "agreeNotApproved": sum(1 for l in both if not l["gtopdbApproved"] and not l["chemblApproved"]),
            "gtopdbOnly": len(dis_g), "chemblOnly": len(dis_c),
            "approvedCompounds": sum(1 for l in ligands if l["isApprovedDrug"])}

# --- sanity checks ---------------------------------------------------------------
checks = {}
lig_ids, rec_ids = {l["_id"] for l in ligands}, {r["_id"] for r in receptors}
checks["recordsWithUnknownReceptor"] = sum(1 for a in acts if a["receptorId"] not in rec_ids)
checks["recordsWithUnknownCompound"] = sum(1 for a in acts if a["ligandId"] not in lig_ids)
checks["compoundsWithNoRecord"] = len(lig_ids - {a["ligandId"] for a in acts})
ref_ids = {r["pmid"] for r in refs}
cited = {p for a in acts for p in a.get("referencePmids") or []}
checks["recordPmidsNotInReferenceTable"] = len(cited - ref_ids)
out_of_range = [a for a in quant if not (1e-6 <= a["valueNm"] <= 1e9)]
checks["recordValuesOutside1fMto1M"] = len(out_of_range)
lists["values_out_of_range.tsv"] = [f"{a['receptorGene']}\t{a['ligandName']}\t{a['assayType']}\t{a['valueNm']}\t{a.get('sourceRecordId')}" for a in out_of_range]
checks["recordsWithNonHumanSpecies"] = sum(1 for a in acts if a.get("species") not in (None, "Homo sapiens"))
checks["recordsWithNoSpecies"] = sum(1 for a in acts if not a.get("species"))
checks["recordsWithSpeciesNotStatedByAssay"] = sum(1 for a in acts if a.get("species") and not a.get("speciesStated"))

NONHUMAN = re.compile(r"\b(rat|rats|mouse|mice|murine|bovine|porcine|pig|guinea[- ]pig|rabbit|monkey|rhesus|dog|canine|hamster|calf|sheep|chicken|zebrafish)\b", re.I)
CELL = re.compile(r"\b(CHO|BHK|NIH[/ -]?3T3|COS-?[17]|expressed in|transfected)\b", re.I)
by_triple, nonhuman_text, n_meas, meas_out = defaultdict(lambda: defaultdict(list)), [], 0, 0
with gzip.open(src / "measurements.jsonl.gz", "rt") as fh:
    for line in fh:
        m = json.loads(line)
        n_meas += 1
        if m.get("valueNm") is not None and not (1e-6 <= m["valueNm"] <= 1e9):
            meas_out += 1
        desc = m.get("assayDescription") or ""
        if m.get("species") == "Homo sapiens" and NONHUMAN.search(desc) and "human" not in desc.lower():
            nonhuman_text.append(f"{m['id']}\t{m.get('receptorGene')}\t{'cell line or expression system named' if CELL.search(desc) else 'no expression system named'}\t{desc[:220]}")
        if m.get("pValue") is not None:
            doc = ",".join(m.get("pmids") or []) or m.get("doi") or m.get("patentId") or m.get("docId") or m.get("assayId") or m["id"]
            by_triple[(m["receptorId"], m["ligandId"], m["assayType"])][doc].append((m["pValue"], m["id"]))
checks["measurements"] = n_meas
checks["measurementValuesOutside1fMto1M"] = meas_out
checks["humanLabeledMeasurementsWhoseAssayTextNamesAnotherSpeciesAndNotHuman"] = len(nonhuman_text)
checks["  ...of which no expression system is named in the text"] = sum(1 for x in nonhuman_text if "\tno expression system named\t" in x)
lists["nonhuman_text_candidates.tsv"] = nonhuman_text
unit = []
for (rid, lid, t), docs in by_triple.items():
    if len(docs) < 3:
        continue
    med = {d: sorted(v)[len(v) // 2][0] for d, v in docs.items()}
    for d, v in docs.items():
        rest = sorted(x for k, x in med.items() if k != d)
        centre = rest[(len(rest) - 1) // 2]
        spread_rest = rest[-1] - rest[0]
        delta = med[d] - centre
        for k in (3, 6):
            if abs(abs(delta) - k) <= 0.15 and spread_rest <= 1.0:
                unit.append(f"{rid}\t{lid}\t{t}\t{d}\t{med[d]:.2f}\t{centre:.2f}\t{delta:+.2f}\t10^{k}\t{v[0][1]}")
checks["unitOutlierCandidates(doc differs by 3 or 6 +-0.15 log from >=2 other docs that agree within 1 log)"] = len(unit)
lists["unit_outlier_candidates.tsv"] = unit

# --- receptors with no data where the upstream source has data -------------------
with_records = {a["receptorId"] for a in acts}
no_struct_but_rcsb = [r["gene"] for r in receptors if not r.get("structures") and r.get("otherPdbEntries")]
chembl_targets = rep["chemblMapping"]
zero = {
    "receptorsWithNoRecord": n - len(with_records),
    "receptorsWithNoGpcrdbStructureButRcsbEntries": no_struct_but_rcsb,
    "receptorsWithEnsemblIdButNoExpression": [r["gene"] for r in receptors if r.get("ensemblIds") and not r.get("expression")],
    "receptorsWithEnsemblIdButNoDisease": sum(1 for r in receptors if r.get("ensemblId") and not r.get("diseases")),
    "receptorsWithChemblTargetButNoRecord": rep.get("chemblFilter", {}).get("targetsWithActivitiesButNoKeptMeasurement"),
}

result = {"build": manifest.get("release"), "classes": classes,
          "approvedFlag": approved, "sanity": checks, "zeroData": zero, "hpaTissues": len(tissues),
          "sources": manifest["sources"]}
(out / "e_audit.json").write_text(json.dumps(result, indent=1))
for name, rows in lists.items():
    (out / name).write_text("\n".join(rows) + ("\n" if rows else ""))
md = ["| Data class | Total | Referenced | Unreferenced | Withheld | Basis of the reference |", "|---|---:|---:|---:|---:|---|"]
md += [f"| {c['class']} | {c['total']:,} | {c['referenced']:,} | {c['unreferenced']:,} | {c['withheld']:,} | {c['basis']} |" for c in classes]
(out / "e_audit.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
print(json.dumps({"approvedFlag": approved, "sanity": checks, "zeroData": zero, "hpaTissues": len(tissues)}, indent=1))
