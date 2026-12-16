"""Compare the hand-entered coupling of release 2026.12.16 with the sourced coupling.

Usage: python3 -I f1_coupling_compare.py <old receptors.tsv> <new etl/out/receptors.json> <out.tsv>

Old: column primary_coupling of the published receptors.tsv (hand-entered table).
New: gProteinCoupling (GtoPdb annotation relayed by GproteinDb) and couplingEvidence
(laboratory rows) written by etl/s09_coupling.py.
Each old assignment (receptor, family) is classified once, in this order:
  gtopdb-primary     GtoPdb lists the family as primary for the receptor
  gtopdb-secondary   GtoPdb lists it as secondary
  laboratory-only    no GtoPdb listing, but at least one laboratory row ranks the family (rank >= 1)
  unsupported        none of the above; the assignment is dropped
"""
import csv, json, sys
from collections import Counter
NAME = {"Gs": "Gs", "Gi/Go": "Gi/o", "Gq/G11": "Gq/11", "G12/G13": "G12/13"}
old_path, new_path, out_path = sys.argv[1:4]
new = {r["_id"]: r for r in json.load(open(new_path))}
rows, c = [], Counter()
receptors = set()
for r in csv.DictReader(open(old_path), delimiter="\t"):
    fams = [f for f in (r.get("primary_coupling") or "").split("|") if f.strip()]
    if not fams:
        continue
    receptors.add(r["receptor_id"])
    rid = r["receptor_id"]
    n = new.get(rid, {})
    gto = {x["family"]: x["primary"] for x in n.get("gProteinCoupling", [])}
    lab = {f for e in n.get("couplingEvidence", []) for f, k in e["ranks"].items() if k >= 1}
    for f in fams:
        f = NAME[f.strip()]
        if gto.get(f) is True: v = "gtopdb-primary"
        elif f in gto: v = "gtopdb-secondary"
        elif f in lab: v = "laboratory-only"
        else: v = "unsupported"
        c[v] += 1
        rows.append((rid, r.get("gene", ""), f, v, ";".join(sorted(k for k, p in gto.items() if p)),
                     ";".join(sorted(k for k, p in gto.items() if not p)), ";".join(sorted(lab))))
with open(out_path, "w") as fh:
    fh.write("receptor\tgene\told_family\tverdict\tgtopdb_primary\tgtopdb_secondary\tlaboratory_families\n")
    for row in rows: fh.write("\t".join(row) + "\n")
print("old assignments", len(rows), "on receptors", len(receptors))
for k in ("gtopdb-primary", "gtopdb-secondary", "laboratory-only", "unsupported"): print(k, c[k])
print("receptors with an old assignment and no new coupling of any kind:",
      len({r[0] for r in rows} - {k for k, v in new.items() if v.get("gProteinCoupling") or v.get("couplingEvidence")}))
