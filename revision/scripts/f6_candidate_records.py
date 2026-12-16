"""Print the ChEMBL source record of given activities (read-only, pinned local ChEMBL).

Usage (inside the ETL container): python /app/revision/scripts/f6_candidate_records.py <activity_id> ...
"""
import sys
sys.path.insert(0, "/app/etl")
from common import get_chembl_db
db = get_chembl_db(); c = db.cursor(dictionary=True)
for act in sys.argv[1:]:
    c.execute("""SELECT a.activity_id, a.standard_type, a.standard_relation, a.standard_value, a.standard_units,
      a.type AS published_type, a.relation AS published_relation, a.value AS published_value, a.units AS published_units,
      a.pchembl_value, a.data_validity_comment, a.activity_comment, s.chembl_id AS assay, s.description, s.assay_organism,
      s.confidence_score, t.chembl_id AS target, t.pref_name AS target_name, d.chembl_id AS doc, d.pubmed_id, d.patent_id, d.year, d.title
      FROM activities a JOIN assays s USING (assay_id) JOIN target_dictionary t ON t.tid = s.tid JOIN docs d ON d.doc_id = a.doc_id
      WHERE a.activity_id = %s""", (act,))
    for r in c.fetchall():
        print("\t".join(f"{k}={v}" for k, v in r.items()))
