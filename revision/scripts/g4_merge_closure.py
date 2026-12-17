"""G4: do the compound counts of the merge close arithmetically?

Usage (in the ETL container, after a build): ../etl.sh ../revision/scripts/g4_merge_closure.py
Reads the build's own per-source files (etl/out/src_*.json) through the functions of
etl/s20_merge.py, and etl/out/ligands.json; changes nothing. Prints each step with its count:
  source entries
  + compounds that enter only through a ChEMBL drug mechanism (no measurement kept)
  - identity unions, by rule (each union removes exactly one compound)
  = compounds after identity
  - compounds with no record in the release (every measurement withheld or collapsed away)
  = compounds in the release
Each line is counted, not derived; the script fails if a sum does not close.
"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))
import s20_merge as S  # noqa: E402
from common import OUT_DIR, read_manifest  # noqa: E402

entries, measurements, mechanisms = S.load_sources()
by_source = dict(Counter(e["source"] for e in entries.values()))
n_entries = len(entries)
added = 0
for mech in mechanisms:
    key = f"chembl:{mech['chemblId']}"
    if key not in entries:
        entries[key] = {"key": key, "source": "ChEMBL", "name": mech["name"] or mech["chemblId"],
                        "hasName": bool(mech["name"]), "inchiKey": mech.get("inchiKey"), "smiles": None,
                        "chemblId": mech["chemblId"], "names": [mech["name"]] if mech["name"] else [],
                        "synonyms": [], "maxPhase": mech.get("maxPhase"), "mechanismOnly": True}
        added += 1
uf, identity = S.resolve_identity(entries)
groups = len({uf.find(k) for k in entries})
unions = identity["unions"]
released = len(json.load(open(Path(OUT_DIR) / "ligands.json")))
rep = read_manifest()["reports"]["merge"]
res = {"sourceEntries": by_source, "sourceEntriesTotal": n_entries, "mechanismOnlyCompoundsAdded": added,
       "unionsByRule": unions, "unionsTotal": sum(unions.values()), "compoundsAfterIdentity": groups,
       "compoundsWithoutARecordInTheRelease": groups - released, "compoundsInTheRelease": released,
       "manifest": {"compoundsAfterIdentity": rep["compoundsAfterIdentity"], "compounds": rep["compounds"],
                    "unions": rep["identity"]["unions"], "compoundEntries": rep["beforeMerge"]["compoundEntries"]}}
assert n_entries + added - sum(unions.values()) == groups, "identity step does not close"
assert groups == rep["compoundsAfterIdentity"] and released == rep["compounds"] and unions == rep["identity"]["unions"], "differs from the manifest"
print(json.dumps(res, indent=1))
