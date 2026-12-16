"""A1, A2, A5: before/after numbers for the duplicate, assay-constant and
action-label corrections.

Usage: python3 a_reports.py <prod export dir> <new etl/out dir> <output dir>
  prod export dir : ligands.jsonl, bioactivities.jsonl exported from the
                    production database (the build the referees saw)
  new out dir     : ligands.json, bioactivities.json, measurements.jsonl.gz
No network. Writes a_reports.json and a1_residual_*.tsv.

Residual duplicate rate (A1), computed on the NEW build:
  (a) two compounds with the same full InChIKey           -> must be 0
  (b) per receptor, one compound name on several compound ids
      (normalised name: case, whitespace, punctuation removed); these are
      distinct structures by rule (their InChIKeys differ) and are listed
  (c) per receptor, compounds sharing the InChIKey connectivity block (first 14
      characters) but not the full key: stereoisomers / isotopologues / charge
      states kept apart on purpose; listed
  rate = receptor-compound pairs involved in (b) / all receptor-compound pairs.
  (d) rows per (receptor, compound, assay type): the old build shows one row per
      source, so a compound appears several times with the same assay type;
      the new build must have exactly one.
What a failed merge would read: (d) > 0 in the new build, benperidol and
blonanserin with two Ki rows each at DRD2 as in the old build, and (a) > 0.
"""
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "etl"))
from common import norm_name  # noqa: E402

old_dir, new_dir, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
jl = lambda p: [json.loads(x) for x in open(p)]  # noqa: E731
old_acts = jl(old_dir / "bioactivities.jsonl")
old_ligs = jl(old_dir / "ligands.jsonl")
new_acts = json.load(open(new_dir / "bioactivities.json"))
new_ligs = json.load(open(new_dir / "ligands.json"))
NAMES = ["benperidol", "rotigotine", "blonanserin", "pramipexole", "cannabidiol", "lisuride"]
UNANNOTATED = {"Unknown", "Not annotated", None, ""}


def action_stats(acts, receptor=None):
    rows = [a for a in acts if receptor is None or a["receptorId"] == receptor]
    pairs = {}
    for a in rows:
        pairs[(a["receptorId"], a["ligandId"])] = a["action"]
    return {
        "records": len(rows),
        "recordsUnannotated": sum(1 for a in rows if a["action"] in UNANNOTATED),
        "recordsUnannotatedFraction": round(sum(1 for a in rows if a["action"] in UNANNOTATED) / len(rows), 4),
        "receptorCompoundPairs": len(pairs),
        "pairsUnannotated": sum(1 for v in pairs.values() if v in UNANNOTATED),
        "pairsUnannotatedFraction": round(sum(1 for v in pairs.values() if v in UNANNOTATED) / len(pairs), 4),
        "byAction": dict(Counter(a["action"] for a in rows).most_common()),
        "bySource": dict(Counter(a["source"] for a in rows).most_common()),
    }


def named(acts, receptor="drd2_human"):
    res = {}
    for n in NAMES:
        hits = [a for a in acts if a["receptorId"] == receptor and norm_name(a["ligandName"]) == n]
        res[n] = {
            "compoundIds": sorted({a["ligandId"] for a in hits}),
            "records": [{k: a.get(k) for k in ("ligandId", "ligandName", "assayType", "valueNm", "action", "source",
                                                "nMeasurements", "pMin", "pMax", "sourceRecordId", "referencePmid",
                                                "referenceDoi", "referencePatent", "species", "speciesStated",
                                                "inDefaultView")} for a in hits],
        }
    return res


def dup_names(acts):
    """(receptor, normalised name) carried by more than one compound id."""
    ids = defaultdict(set)
    for a in acts:
        n = norm_name(a["ligandName"])
        if n:
            ids[(a["receptorId"], n)].add(a["ligandId"])
    return {k: sorted(v) for k, v in ids.items() if len(v) > 1}


result = {"before": {"records": len(old_acts), "compounds": len(old_ligs),
                     "compoundsBySource": dict(Counter(l["source"] for l in old_ligs)),
                     "recordsBySource": dict(Counter(a["source"] for a in old_acts)),
                     "compoundsWithInchiKey": sum(1 for l in old_ligs if l.get("inchiKey")),
                     "drd2": action_stats(old_acts, "drd2_human"), "siteWide": action_stats(old_acts),
                     "named": named(old_acts)},
          "after": {"records": len(new_acts), "compounds": len(new_ligs),
                    "compoundsBySources": dict(Counter(" + ".join(l["sources"]) for l in new_ligs)),
                    "compoundsWithInchiKey": sum(1 for l in new_ligs if l.get("inchiKey")),
                    "drd2": action_stats(new_acts, "drd2_human"), "siteWide": action_stats(new_acts),
                    "named": named(new_acts)}}

def repeated_rows(acts, receptor=None):
    c = Counter((a["receptorId"], a["ligandId"], a["assayType"]) for a in acts
                if receptor is None or a["receptorId"] == receptor)
    return {"triples": len(c), "triplesWithSeveralRows": sum(1 for v in c.values() if v > 1),
            "surplusRows": sum(v - 1 for v in c.values() if v > 1)}


result["repeatedRows"] = {"before": {"siteWide": repeated_rows(old_acts), "drd2": repeated_rows(old_acts, "drd2_human")},
                          "after": {"siteWide": repeated_rows(new_acts), "drd2": repeated_rows(new_acts, "drd2_human")}}
old_dups, new_dups = dup_names(old_acts), dup_names(new_acts)
old_pairs = len({(a["receptorId"], a["ligandId"]) for a in old_acts})
new_pairs = len({(a["receptorId"], a["ligandId"]) for a in new_acts})
by_key = defaultdict(list)
for l in new_ligs:
    if l.get("inchiKey"):
        by_key[l["inchiKey"]].append(l["_id"])
same_key = {k: v for k, v in by_key.items() if len(v) > 1}
lig = {l["_id"]: l for l in new_ligs}
block = defaultdict(set)
for a in new_acts:
    k = lig[a["ligandId"]].get("inchiKey")
    if k:
        block[(a["receptorId"], k[:14])].add(a["ligandId"])
block_multi = {k: sorted(v) for k, v in block.items() if len(v) > 1}
result["residualDuplicates"] = {
    "before": {"receptorNameGroupsOnSeveralCompoundIds": len(old_dups),
               "pairsInvolved": sum(len(v) for v in old_dups.values()), "allPairs": old_pairs,
               "rate": round(sum(len(v) for v in old_dups.values()) / old_pairs, 5)},
    "after": {"compoundsSharingAFullInchiKey": len(same_key),
              "receptorNameGroupsOnSeveralCompoundIds": len(new_dups),
              "pairsInvolved": sum(len(v) for v in new_dups.values()), "allPairs": new_pairs,
              "rate": round(sum(len(v) for v in new_dups.values()) / new_pairs, 5),
              "receptorConnectivityGroupsWithSeveralStereoOrIsotopeForms": len(block_multi)},
}
with open(out / "a1_residual_same_name.tsv", "w") as fh:
    fh.write("receptor_id\tnormalised_name\tcompound_ids\tinchikeys\n")
    for (rid, n), ids in sorted(new_dups.items()):
        fh.write(f"{rid}\t{n}\t{','.join(ids)}\t{','.join(str(lig[i].get('inchiKey')) for i in ids)}\n")
with open(out / "a1_residual_same_connectivity.tsv", "w") as fh:
    fh.write("receptor_id\tinchikey_block\tcompound_ids\tnames\n")
    for (rid, b), ids in sorted(block_multi.items()):
        fh.write(f"{rid}\t{b}\t{','.join(ids)}\t{' | '.join(lig[i]['name'] for i in ids)}\n")

# A2: is any 0.0149 nM Kd left for pramipexole at DRD2 among all measurements?
left = []
with gzip.open(new_dir / "measurements.jsonl.gz", "rt") as fh:
    for line in fh:
        if '"drd2_human"' in line:
            m = json.loads(line)
            if m["assayType"] == "Kd" and m.get("valueNm") is not None and abs(m["valueNm"] - 0.0149) < 1e-9:
                left.append({k: m.get(k) for k in ("id", "ligandName", "valueNm", "assayId", "docId")})
result["a2"] = {"drd2KdMeasurementsEqualTo0.0149nM": left,
                "beforeDrd2KdRecordsEqualTo0.0149nM": [
                    {k: a.get(k) for k in ("ligandName", "valueNm", "referencePmid")}
                    for a in old_acts if a["receptorId"] == "drd2_human" and a["assayType"] == "Kd"
                    and a.get("valueNm") is not None and abs(a["valueNm"] - 0.0149) < 1e-9]}
(out / "a_reports.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
brief = json.loads(json.dumps(result))
for side in ("before", "after"):
    for scope in ("drd2", "siteWide"):
        brief[side][scope].pop("byAction", None)
print(json.dumps(brief, indent=1, ensure_ascii=False)[:9000])
