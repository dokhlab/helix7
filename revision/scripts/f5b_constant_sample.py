"""F5b: a simple random sample of the ChEMBL values withheld as assay constants,
with the source record of each and how the value is distributed in its assay.

Usage (inside the ETL container): python /app/revision/scripts/f5b_constant_sample.py <chembl_withheld.tsv> <out dir>
random.Random(20261216).sample over the activity ids sorted numerically, n = 60. Read-only.
For each sampled value: the published value, unit and relation, ChEMBL's comments, the
assay description, the number of molecules in the assay, how many carry this exact
standard value, and whether it is the largest or the smallest value of the assay.
No verdict is written here.
"""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, "/app/etl")
from common import get_chembl_db  # noqa: E402

src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
ids = sorted(int(r["activity_id"]) for r in csv.DictReader(open(src), delimiter="\t")
             if r["rule"] == "value shared across molecules of one assay")
sample = random.Random(20261216).sample(ids, 60)
db = get_chembl_db(); cur = db.cursor(dictionary=True)
head = ["activity_id", "assay", "standard_type", "standard_value_nM", "published_type", "published_relation",
        "published_value", "published_units", "activity_comment", "data_validity_comment", "molecules_in_assay",
        "molecules_with_this_value", "distinct_values_in_assay", "is_assay_max", "is_assay_min", "pubmed_id", "doc_type",
        "description"]
lines = []
for a in sample:
    cur.execute("""SELECT a.activity_id, a.assay_id, s.chembl_id AS assay, a.standard_type, a.standard_value, a.type AS published_type,
        a.relation AS published_relation, a.value AS published_value, a.units AS published_units, a.activity_comment,
        a.data_validity_comment, d.pubmed_id, d.doc_type, s.description
        FROM activities a JOIN assays s USING (assay_id) JOIN docs d ON d.doc_id = a.doc_id WHERE a.activity_id = %s""", (a,))
    r = cur.fetchone()
    cur.execute("""SELECT COUNT(DISTINCT molregno) AS n, COUNT(DISTINCT standard_value) AS v, MAX(standard_value) AS mx,
        MIN(standard_value) AS mn, COUNT(DISTINCT CASE WHEN standard_value = %s THEN molregno END) AS same
        FROM activities WHERE assay_id = %s AND standard_type = %s AND standard_value IS NOT NULL""",
                (r["standard_value"], r["assay_id"], r["standard_type"]))
    g = cur.fetchone()
    lines.append([r["activity_id"], r["assay"], r["standard_type"], float(r["standard_value"]), r["published_type"],
                  r["published_relation"], r["published_value"], r["published_units"], r["activity_comment"],
                  r["data_validity_comment"], g["n"], g["same"], g["v"], int(r["standard_value"] == g["mx"]),
                  int(r["standard_value"] == g["mn"]), r["pubmed_id"], r["doc_type"],
                  (r["description"] or "").replace("\t", " ").replace("\n", " ")[:400]])
with (out / "f5b_constant_sample.tsv").open("w", newline="") as fh:
    w = csv.writer(fh, delimiter="\t"); w.writerow(head); w.writerows(lines)
print(f"population {len(ids)} values; sample {len(lines)}")
