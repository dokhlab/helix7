"""F5: what the three withholding rules removed, read against the source record.

Usage (inside the ETL container): python /app/revision/scripts/f5_sample.py <out dir>
Reads etl/out/{nonhuman,review,unit}_withheld.tsv of the current build and the
pinned local ChEMBL. Read-only. Writes, into <out dir>:
  f5_nonhuman_assays.tsv   every assay the non-human rule withheld (a census, not a sample)
  f5_review_sample.tsv     a simple random sample of the values the review rule withheld
                           (random.Random(20261216).sample, n = 60), with the ChEMBL assay record
  f5_unit_sets.tsv         every value of the document-receptor sets the unit rule withheld,
                           with the published value and unit ChEMBL stores (a census)
The verdict columns are filled by a reader afterwards; this script writes none.
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, "/app/etl")
from common import OUT_DIR, get_chembl_db  # noqa: E402

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
db = get_chembl_db(); cur = db.cursor(dictionary=True)
rows = lambda f: list(csv.DictReader(open(OUT_DIR / f), delimiter="\t"))  # noqa: E731
ASSAY = """SELECT s.chembl_id AS assay, s.description, s.assay_organism, s.assay_tax_id, s.assay_tissue, s.assay_cell_type,
  s.confidence_score, s.assay_type, t.chembl_id AS target, t.pref_name AS target_name, t.organism AS target_organism,
  d.chembl_id AS doc, d.pubmed_id, d.doi, d.year, d.journal, d.title
  FROM assays s JOIN target_dictionary t ON t.tid = s.tid JOIN docs d ON d.doc_id = s.doc_id WHERE s.chembl_id = %s"""
ACT = """SELECT a.activity_id, a.standard_type, a.standard_value, a.standard_units, a.type AS published_type,
  a.value AS published_value, a.units AS published_units, a.data_validity_comment, s.chembl_id AS assay,
  s.description, s.assay_organism, d.pubmed_id, d.doi, d.title
  FROM activities a JOIN assays s USING (assay_id) JOIN docs d ON d.doc_id = a.doc_id WHERE a.activity_id = %s"""


def write(name, header, lines):
    with (out / name).open("w", newline="") as fh:
        w = csv.writer(fh, delimiter="\t"); w.writerow(header); w.writerows(lines)
    print(f"{name}: {len(lines)} rows")


def clean(v):
    return "" if v is None else str(v).replace("\t", " ").replace("\n", " ")


non = rows("nonhuman_withheld.tsv")
by_assay = {}
for r in non:
    by_assay.setdefault((r["assay_id"], r["receptor_id"], r["reason"]), []).append(r)
lines = []
for (assay, rid, reason), members in sorted(by_assay.items()):
    cur.execute(ASSAY, (assay,)); a = cur.fetchone() or {}
    lines.append([assay, rid, reason, len(members)] + [clean(a.get(k)) for k in (
        "description", "assay_organism", "assay_tissue", "assay_cell_type", "confidence_score", "target",
        "target_name", "target_organism", "pubmed_id", "doi", "year", "title")])
write("f5_nonhuman_assays.tsv", ["assay", "receptor_id", "rule_reason", "values_withheld", "description",
      "assay_organism", "assay_tissue", "assay_cell_type", "confidence_score", "target", "target_name",
      "target_organism", "pubmed_id", "doi", "year", "title"], lines)

rev = rows("review_withheld.tsv")
sample = random.Random(20261216).sample(sorted(rev, key=lambda r: r["measurement_id"]), 60)
lines = []
for r in sample:
    cur.execute(ASSAY, (r["assay_id"],)); a = cur.fetchone() or {}
    lines.append([r["measurement_id"], r["receptor_id"], r["compound_key"], r["assay_type"], r["value_nM"], r["pmid"],
                  r["assay_id"]] + [clean(a.get(k)) for k in ("description", "assay_organism", "assay_tissue",
                  "assay_cell_type", "confidence_score", "target_organism", "journal", "year", "title")])
write("f5_review_sample.tsv", ["measurement_id", "receptor_id", "compound", "assay_type", "value_nM", "pmid", "assay",
      "description", "assay_organism", "assay_tissue", "assay_cell_type", "confidence_score", "target_organism",
      "journal", "year", "title"], lines)
print(f"review rule: population {len(rev)} values, {len({r['pmid'] for r in rev})} documents; sample 60 values, "
      f"{len({r['pmid'] for r in sample})} documents")

lines = []
for r in rows("unit_withheld.tsv"):
    act = r["measurement_id"].split(":")
    a = {}
    if act[0] == "chembl":
        cur.execute(ACT, (act[1],)); a = cur.fetchone() or {}
    lines.append([r["measurement_id"], r["receptor_id"], r["compound_id"], r["assay_type"], r["value_nM"], r["document"]]
                 + [clean(a.get(k)) for k in ("published_type", "published_value", "published_units", "standard_value",
                    "standard_units", "data_validity_comment", "assay", "description", "assay_organism", "doi", "title")])
write("f5_unit_sets.tsv", ["measurement_id", "receptor_id", "compound", "assay_type", "value_nM", "document",
      "published_type", "published_value", "published_units", "standard_value", "standard_units",
      "data_validity_comment", "assay", "description", "assay_organism", "doi", "title"], lines)
