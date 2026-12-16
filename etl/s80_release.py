"""Stage 80 — release: identifier, manifest and bulk download files.

Every build is a release. Its id is HELIX7_RELEASE if set, otherwise
YYYY.MM.DD of the build (UTC). The release directory holds
  manifest.json     the upstream version each stage read, and build reports
  receptors.tsv     one row per receptor
  compounds.tsv.gz  one row per compound, with its cross-database identifiers
  records.tsv.gz    one row per receptor, compound and assay type (every record; in_default_view marks the page default)
  measurements.tsv.gz  every independent measurement behind the records, uncapped
  references.tsv.gz    every PubMed reference cited, validated against NCBI
  structures.tsv, diseases.tsv.gz, expression.tsv.gz, variants.tsv.gz
  helix7-<id>.json.gz  the full documents (receptors, compounds, records)
  SHA256SUMS, README.txt
under HELIX7_RELEASE_DIR (default: <app>/releases/<id>/). Earlier releases are
left in place: that directory is the archive.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import shutil
from pathlib import Path

from common import ETL_DIR, OUT_DIR, read_manifest, read_out

NOW = dt.datetime.now(dt.timezone.utc)
RELEASE_ROOT = Path(os.environ.get("HELIX7_RELEASE_DIR") or ETL_DIR.parent / "releases")


def published(release_id: str) -> bool:
    """A release is published once its index.json exists; that file is written last."""
    return (RELEASE_ROOT / release_id / "index.json").exists()


def choose_release_id() -> str:
    """A published release is never written again.

    HELIX7_RELEASE names the release; if that id is already published the stage
    stops. Without it the id is the UTC date, and a second build on one day
    gets the next free suffix (2027.01.01, 2027.01.01.2, ...).
    """
    asked = os.environ.get("HELIX7_RELEASE")
    base = asked or NOW.strftime("%Y.%m.%d")
    if not published(base):
        return base
    if asked:
        raise SystemExit(f"release {base} is already published and cannot be overwritten; choose another id")
    n = 2
    while published(f"{base}.{n}"):
        n += 1
    return f"{base}.{n}"


RELEASE_ID = choose_release_id()


def join(values) -> str:
    return "|".join(str(v) for v in values if v not in (None, ""))


def write_tsv(path: Path, header: list[str], rows) -> int:
    n = 0
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        for row in rows:
            w.writerow(["" if v is None else v for v in row])
            n += 1
    return n


def main() -> None:
    print(f"=== Helix7 ETL stage 80: release {RELEASE_ID} ===")
    receptors = read_out("receptors.json")
    ligands = read_out("ligands.json")
    acts = read_out("bioactivities.json")
    refs = read_out("references.json")
    stats = read_out("stats.json")
    # Files are written to a hidden build directory and moved into place in one
    # step at the end, so a failed build leaves no half-written release.
    final = RELEASE_ROOT / RELEASE_ID
    out = RELEASE_ROOT / f".build-{RELEASE_ID}"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    manifest = read_manifest()
    manifest["release"] = {
        "id": RELEASE_ID,
        "builtAt": NOW.isoformat(),
        "gitCommit": os.environ.get("HELIX7_GIT_COMMIT"),
        "license": "CC BY-SA 4.0",
    }
    manifest["counts"] = {k: v for k, v in stats.items() if k not in ("_id",)}
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))

    files: dict[str, int] = {}
    files["receptors.tsv"] = write_tsv(
        out / "receptors.tsv",
        ["receptor_id", "gene", "name", "uniprot", "ensembl_gene", "chembl_target", "class", "family",
         "is_olfactory", "is_orphan", "structures", "compounds", "approved_drugs", "diseases",
         "literature_count", "score", "development_level", "primary_coupling", "secondary_coupling",
         "coupling_gtopdb_target"],
        ([r["_id"], r["gene"], r["name"], r["uniprot"], r.get("ensemblId"), r.get("chemblTargetId"),
          r["classification"]["classCode"], r["classification"].get("family"),
          int(r["isOlfactory"]), int(r["isOrphan"]), r.get("structureCount", 0), r.get("ligandCount", 0),
          r.get("approvedDrugCount", 0), r.get("diseaseCount", 0),
          (r.get("devInterest") or {}).get("raw", {}).get("citationCount"),
          (r.get("devInterest") or {}).get("score"), (r.get("devInterest") or {}).get("tdl"),
          join(c["family"] for c in r.get("gProteinCoupling") or [] if c["primary"]),
          join(c["family"] for c in r.get("gProteinCoupling") or [] if not c["primary"]),
          next((c.get("sourceId") for c in r.get("gProteinCoupling") or []), None)]
         for r in receptors),
    )
    files["compounds.tsv.gz"] = write_tsv(
        out / "compounds.tsv.gz",
        ["compound_id", "name", "inchikey", "smiles", "gtopdb_ligand_ids", "chembl_ids", "pubchem_cids",
         "sources", "max_phase_chembl", "approved_gtopdb", "approved_chembl", "is_approved_drug", "synonyms",
         "other_inchikeys"],
        ([l["_id"], l["name"], l.get("inchiKey"), l.get("smiles"), join(l.get("gtopdbIds") or []),
          join(l.get("chemblIds") or []), join(l.get("pubchemCids") or []), join(l.get("sources") or []),
          l.get("maxPhase"), l.get("gtopdbApproved"), l.get("chemblApproved"), int(l["isApprovedDrug"]),
          join(l.get("synonyms") or []), join(l.get("otherInchiKeys") or [])] for l in ligands),
    )
    files["records.tsv.gz"] = write_tsv(
        out / "records.tsv.gz",
        ["record_id", "receptor_id", "gene", "uniprot", "compound_id", "compound_name", "action",
         "action_source", "action_conflict", "assay_type", "relation", "value_nM", "p_value",
         "n_measurements", "n_documents", "p_min", "p_max", "species", "species_stated_by_source",
         "source", "source_record", "source_url", "pmid", "doi", "patent", "reference_kind",
         "in_default_view", "species_in_text", "receptor_state", "approved_per", "assay_description"],
        ([a["_id"], a["receptorId"], a["receptorGene"], a["receptorUniprot"], a["ligandId"], a["ligandName"],
          a["action"], a.get("actionSource"), int(bool(a.get("actionConflict"))), a["assayType"],
          a.get("relation"), a.get("valueNm"), a.get("pValue"), a.get("nMeasurements"), a.get("nDocuments"),
          a.get("pMin"), a.get("pMax"), a.get("species"), int(bool(a.get("speciesStated"))), a["source"],
          a.get("sourceRecordId"), a.get("sourceUrl"), join(a.get("referencePmids") or []),
          a.get("referenceDoi"), a.get("referencePatent"), a.get("referenceKind"),
          int(bool(a.get("inDefaultView", True))), a.get("speciesInText"), a.get("receptorState"),
          join(f"{x['source']}:{x['id']}" for x in a.get("approvalRefs") or []), (a.get("assayDescription") or "").replace("\t", " ").replace("\n", " ")] for a in acts),
    )

    def measurement_rows():
        with gzip.open(OUT_DIR / "measurements.jsonl.gz", "rt", encoding="utf-8") as fh:
            for line in fh:
                m = json.loads(line)
                yield [m["id"], m["source"], m["receptorId"], m.get("receptorGene"), m["ligandId"],
                       m.get("ligandName"), m["assayType"], m.get("typeRaw"), m.get("relation"),
                       m.get("valueNm"), m.get("pValue"), m.get("action"), m.get("species"),
                       int(bool(m.get("speciesStated"))), m.get("assayId"), m.get("docId"),
                       join(m.get("pmids") or []), m.get("doi"), m.get("patentId"), m.get("year"),
                       join(f"{c['source']}:{c['id']}" for c in m.get("alsoReportedBy") or []),
                       m.get("speciesInText"), m.get("receptorState"),
                       (m.get("differsFromOthers") or {}).get("log10"),
                       (m.get("assayDescription") or "").replace("\t", " ").replace("\n", " ")]

    files["measurements.tsv.gz"] = write_tsv(
        out / "measurements.tsv.gz",
        ["measurement_id", "source", "receptor_id", "gene", "compound_id", "compound_name", "assay_type",
         "source_type", "relation", "value_nM", "p_value", "action_in_source", "species",
         "species_stated_by_source", "assay_id", "document_id", "pmid", "doi", "patent", "year",
         "also_reported_by", "species_in_text", "receptor_state", "log10_from_other_documents",
         "assay_description"],
        measurement_rows(),
    )
    files["references.tsv.gz"] = write_tsv(
        out / "references.tsv.gz",
        ["pmid", "first_author", "author_count", "title", "journal", "year", "doi", "receptors_citing"],
        ([x["pmid"], x.get("firstAuthor"), x.get("authorCount"), x.get("title"), x.get("journal"),
          x.get("year"), x.get("doi"), x.get("receptorCount")] for x in refs),
    )
    files["structures.tsv"] = write_tsv(
        out / "structures.tsv",
        ["receptor_id", "gene", "uniprot", "pdb_id", "curated_by", "method", "resolution_A", "state",
         "publication_date", "preferred_chain", "rcsb_status", "rcsb_class", "rcsb_note"],
        [row for r in receptors for row in (
            [[r["_id"], r["gene"], r["uniprot"], s["pdbId"],
              "GPCRdb, consensus construct (not counted)" if s.get("nativeReceptor") is False else "GPCRdb",
              s.get("method"), s.get("resolutionA"),
              s.get("state"), s.get("publicationDate"), s.get("preferredChain"), s.get("rcsbStatus"),
              s.get("rcsbClass"), s.get("rcsbNote")]
             for s in r.get("structures") or []]
            + [[r["_id"], r["gene"], r["uniprot"], s["pdbId"], "RCSB only (not counted)", s.get("method"), None,
                None, s.get("releaseDate"), None, "at RCSB, mapped to this UniProt accession", None, None]
               for s in r.get("otherPdbEntries") or []])],
    )
    files["diseases.tsv.gz"] = write_tsv(
        out / "diseases.tsv.gz",
        ["receptor_id", "gene", "ensembl_gene", "disease_id", "disease", "score", "open_targets_release"],
        ([r["_id"], r["gene"], r.get("ensemblId"), d.get("diseaseId"), d.get("name"), d.get("score"), d.get("release")]
         for r in receptors for d in r.get("diseases") or []),
    )
    files["expression.tsv.gz"] = write_tsv(
        out / "expression.tsv.gz",
        ["receptor_id", "gene", "ensembl_gene", "tissue", "organ_system", "nTPM"],
        ([r["_id"], r["gene"], r.get("ensemblId"), e["tissue"], e.get("organSystem"), e["value"]]
         for r in receptors for e in r.get("expression") or []),
    )
    # One line per coupling statement with the record it rests on: the GtoPdb
    # annotation (primary or secondary) and every laboratory dataset row.
    def coupling_rows():
        for r in receptors:
            for c in r.get("gProteinCoupling") or []:
                yield [r["_id"], r["gene"], "GtoPdb annotation", c["family"],
                       "primary" if c["primary"] else "secondary", None, None, None,
                       f"GtoPdb target {c['sourceId']}" if c.get("sourceId") else None, c.get("sourceUrl"),
                       join(x.get("pmid") for x in c.get("refs") or []), join(x.get("doi") for x in c.get("refs") or [])]
            for e in r.get("couplingEvidence") or []:
                for fam, rank in e["ranks"].items():
                    yield [r["_id"], r["gene"], e["dataset"], fam,
                           f"rank {rank}" if rank else "tested, no coupling", e["biosensor"], e["ligand"],
                           e["parameter"], None, "https://gproteindb.org/signprot/couplings",
                           join(x.get("pmid") for x in e.get("refs") or []), join(x.get("doi") for x in e.get("refs") or [])]

    files["coupling.tsv"] = write_tsv(
        out / "coupling.tsv",
        ["receptor_id", "gene", "dataset", "g_protein_family", "statement", "biosensor", "ligand",
         "parameter", "source_record", "source_url", "pmids", "dois"],
        coupling_rows(),
    )
    if (OUT_DIR / "variants.json").exists():
        files["variants.tsv.gz"] = write_tsv(
            out / "variants.tsv.gz",
            ["receptor_id", "gene", "clinvar_variation_id", "name", "type", "classification",
             "review_status", "last_evaluated", "conditions", "dbsnp", "grch38_vcf", "gnomad_af"],
            ([v["receptorId"], v["gene"], v["variationId"], v["name"], v["type"], v["significance"],
              v["reviewStatus"], v.get("lastEvaluated"), join(v.get("conditions") or []), v.get("dbsnp"),
              v.get("vcf"), v.get("gnomadAf")] for v in read_out("variants.json")),
        )

    # ---- what the rules withheld: one list per rule, as the stages wrote them ----
    def copy_list(name: str, source: str, keep=None) -> None:
        src = OUT_DIR / source
        if not src.exists():
            raise SystemExit(f"{source} is missing: the stage that writes it did not run in this build")
        n = 0
        opener = gzip.open if name.endswith(".gz") else open
        with open(src, encoding="utf-8") as fin, opener(out / name, "wt", encoding="utf-8") as fout:
            for i, line in enumerate(fin):
                if i == 0 or keep is None or keep(line):
                    fout.write(line)
                    n += i > 0
        files[name] = n

    CONSTANT = "value shared across molecules of one assay"
    copy_list("withheld_assay_constants_chembl.tsv.gz", "chembl_withheld.tsv", lambda l: l.rstrip("\n").endswith(CONSTANT))
    copy_list("withheld_assay_constants_pubchem.tsv.gz", "pubchem_shared_value_withheld.tsv")
    copy_list("withheld_review_quoted.tsv", "review_withheld.tsv")
    copy_list("withheld_non_human.tsv", "nonhuman_withheld.tsv")
    copy_list("withheld_unit_shift.tsv", "unit_withheld.tsv")
    copy_list("withheld_out_of_range.tsv", "range_withheld.tsv")
    copy_list("chembl_not_read.tsv.gz", "chembl_withheld.tsv", lambda l: not l.rstrip("\n").endswith(CONSTANT))
    for name in ("excluded_measurements.tsv", "nonhuman_rule_exceptions.tsv", "not_reviews.tsv"):
        shutil.copy(ETL_DIR / "curated" / name, out / f"curated_{name}")
        files[f"curated_{name}"] = sum(1 for _ in open(out / f"curated_{name}")) - 1

    full = out / f"helix7-{RELEASE_ID}.json.gz"
    with gzip.open(full, "wt", encoding="utf-8") as fh:
        json.dump({"release": manifest["release"], "receptors": receptors, "compounds": ligands, "records": acts},
                  fh, ensure_ascii=False, separators=(",", ":"))
    files[full.name] = len(receptors) + len(ligands) + len(acts)

    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True))
    lines = [
        f"Helix7 release {RELEASE_ID}, built {NOW:%Y-%m-%d %H:%M} UTC",
        "License: CC BY-SA 4.0. Upstream versions and build reports: manifest.json.",
        "",
        "file\trows\tbytes",
    ]
    sums = []
    index = []
    for name, rows in files.items():
        p = out / name
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        sums.append(f"{digest}  {name}")
        lines.append(f"{name}\t{rows}\t{p.stat().st_size}")
        index.append({"file": name, "rows": rows, "bytes": p.stat().st_size, "sha256": digest})
    sums.append(f"{hashlib.sha256((out / 'manifest.json').read_bytes()).hexdigest()}  manifest.json")
    (out / "README.txt").write_text("\n".join(lines) + "\n")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    (out / "index.json").write_text(json.dumps(
        {"release": manifest["release"], "sources": manifest.get("sources", {}),
         "counts": manifest["counts"], "reports": manifest.get("reports", {}), "files": index}, indent=1))
    if published(RELEASE_ID):
        raise SystemExit(f"release {RELEASE_ID} was published while this build ran; nothing was overwritten")
    if final.exists():
        shutil.rmtree(final)      # an unpublished leftover: it has no index.json
    out.rename(final)
    print("\n".join(lines[3:]))
    print(f"  -> {final}")


if __name__ == "__main__":
    main()
