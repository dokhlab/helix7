"""G1: PubChem compounds whose PubChem title is a ChEMBL id, against the ChEMBL compound of that id.

Usage: python3 -I g1_pubchem_chembl_pairs.py <etl/out dir> <out dir>
Reads src_pubchem.json and src_chembl.json (per-source files, before any merge). For every
PubChem compound titled CHEMBLnnn whose ChEMBL compound is also in the build it reports whether
the two InChIKeys are identical, share the connectivity block (first 14 characters) or differ in
it, and, per receptor and assay type where both sources carry a value, whether the PubChem value
equals a ChEMBL value of that ChEMBL id within 0.05 log units (the same tolerance the merge uses
for cross-database copies). No file is changed.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
p = json.load(open(src / "src_pubchem.json")); c = json.load(open(src / "src_chembl.json"))
chembl = {m["chemblId"]: m for m in c["molecules"]}
cm = defaultdict(list)
for m in c["measurements"]:
    cm[(m["ligandKey"], m["receptorId"], m["assayType"])].append(m)
pm = defaultdict(list)
for m in p["measurements"]:
    pm[m["ligandKey"]].append(m)
klass, agree, rows = Counter(), Counter(), []
for comp in p["compounds"]:
    if not re.fullmatch(r"CHEMBL\d+", comp["name"] or ""):
        continue
    klass["PubChem compounds titled with a ChEMBL id"] += 1
    other = chembl.get(comp["name"])
    if not other:
        klass["  ChEMBL compound of that id not in the build"] += 1
        continue
    a, b = comp.get("inchiKey") or "", other.get("inchiKey") or ""
    kind = ("identical InChIKey" if a == b and a else "same connectivity block, different stereo or isotope layer"
            if a[:14] == b[:14] and a else "different connectivity block" if a and b else "an InChIKey is missing")
    klass["  " + kind] += 1
    same = diff = only = 0
    for m in pm[comp["key"]]:
        theirs = cm.get((f"chembl:{comp['name']}", m["receptorId"], m["assayType"]))
        if not theirs or m.get("pValue") is None:
            only += 1
        elif any(t.get("pValue") is not None and abs(t["pValue"] - m["pValue"]) <= 0.05 for t in theirs):
            same += 1
        else:
            diff += 1
    agree[(kind, "PubChem value equals a ChEMBL value of that id (0.05 log)")] += same
    agree[(kind, "both have a value at that receptor and assay type, values differ")] += diff
    agree[(kind, "ChEMBL has no value at that receptor and assay type")] += only
    rows.append([comp["key"], comp["name"], a, b, kind, str(same), str(diff), str(only)])
for k, v in klass.items():
    print(f"{v:>7}  {k}")
print()
for (kind, what), v in sorted(agree.items()):
    print(f"{v:>7}  {kind} | {what}")
with (out / "g1_pubchem_chembl_pairs.tsv").open("w") as fh:
    fh.write("pubchem_key\tchembl_id_in_title\tpubchem_inchikey\tchembl_inchikey\tclass\tvalues_equal\tvalues_differ\tno_chembl_value\n")
    fh.writelines("\t".join(r) + "\n" for r in rows)
