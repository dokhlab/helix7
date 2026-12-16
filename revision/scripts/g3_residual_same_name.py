"""G3: compounds left unmerged that carry the same name at one receptor.

Usage: python3 -I g3_residual_same_name.py <release dir> <out dir>
Reads records.tsv.gz and compounds.tsv.gz of the release (the public files).
Definition, with no name excluded:
  group     = one receptor (receptor_id) and one compound_name compared case-insensitively
              (str.casefold after stripping outer spaces);
  flagged   = a group that holds more than one compound_id;
  pairs     = distinct (receptor_id, compound_id);
  rate      = pairs inside flagged groups / all pairs.
Each flagged group is classed by the InChIKeys of its compounds: one key missing, different
connectivity block, or same connectivity block with a different stereo/isotope layer.
The earlier a_reports.py figure dropped names that are database identifiers (its norm_name
returns nothing for them), which is why it was lower; this script drops nothing.
Had the merge on the ChEMBL id not run, the groups whose name is a ChEMBL id would number
in the thousands (2,338 in release 2026.12.16).
"""
import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

rel, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
csv.field_size_limit(10**9)
key = {r["compound_id"]: r["inchikey"] for r in csv.DictReader(gzip.open(rel / "compounds.tsv.gz", "rt"), delimiter="\t")}
groups, pairs = defaultdict(set), set()
for r in csv.DictReader(gzip.open(rel / "records.tsv.gz", "rt"), delimiter="\t"):
    pairs.add((r["receptor_id"], r["compound_id"]))
    groups[(r["receptor_id"], r["compound_name"].strip().casefold())].add(r["compound_id"])
flagged = {k: sorted(v) for k, v in groups.items() if len(v) > 1}
kinds, rows = Counter(), []
for (rid, name), ids in sorted(flagged.items()):
    keys = [key.get(i) or "" for i in ids]
    kind = ("an InChIKey is missing" if not all(keys) else
            "same connectivity block, different stereo or isotope layer" if len({k[:14] for k in keys}) == 1 else
            "different connectivity block")
    idname = "name is a ChEMBL id" if re.fullmatch(r"chembl\d+", name) else "name is not a database id"
    kinds[(idname, kind)] += 1
    rows.append([rid, name, ";".join(ids), ";".join(keys), idname, kind])
involved = sum(len(v) for v in flagged.values())
res = {"release": rel.name, "pairs": len(pairs), "flaggedGroups": len(flagged), "pairsInFlaggedGroups": involved,
       "rate": round(involved / len(pairs), 6), "byKind": {" | ".join(k): v for k, v in sorted(kinds.items())}}
(out / "g3_residual_same_name.json").write_text(json.dumps(res, indent=1))
with (out / "g3_residual_same_name.tsv").open("w") as fh:
    fh.write("receptor_id\tname\tcompound_ids\tinchikeys\tname_kind\tstructure_kind\n")
    fh.writelines("\t".join(r) + "\n" for r in rows)
print(json.dumps(res, indent=1))
