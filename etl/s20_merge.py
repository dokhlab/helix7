"""Stage 20 — merge the three ligand sources into one compound and record set.

Stages 3, 7 and 8 each write what their source says, untouched
(out/src_gtopdb.json, src_chembl.json, src_pubchem.json). This stage is the only
place where sources are combined, so every merge decision is in one file and
is counted in the manifest.

COMPOUND IDENTITY — two source entries are the same compound when
  1. their full standard InChIKeys are equal; or
  2. the Guide to PHARMACOLOGY names the ChEMBL id of the other entry, or PubChem
     gives that ChEMBL id as the title of the compound; or
  3. they share a normalized name (case, whitespace and punctuation removed;
     primary name, INN, or a curated synonym) AND the merged entry would carry
     at most one InChIKey. Two entries with different InChIKeys are never merged
     by name — they are different structures (salts, stereoisomers).

SAME MEASUREMENT — within one receptor, compound and assay type, measurements
from different databases that agree within 0.05 log units are one measurement
when they cite the same PubMed id, or when one of them carries no publication
of its own (a PubChem deposit by BindingDB beside ChEMBL's import of the same
record). The copy from the more curated source is kept (GtoPdb, then ChEMBL,
then PubChem) and the others are listed under it.

ONE RECORD per receptor, compound and assay type. Its value is a real
measurement with its own reference, never an average: the GtoPdb value when the
Guide curated one, otherwise the measurement at the median of all independent
measurements (lower median for an even count). The record also carries the
number of measurements and documents and the observed range.

ACTION — per receptor and compound, never inferred from assay text:
  1. the Guide to PHARMACOLOGY action; else
  2. ChEMBL's curated drug mechanism for that target; else
  3. ChEMBL's action_type on the activities; else "Not annotated".
Within one level the most frequent value wins (ties: the order of ACTION_RANK).
Every annotation is kept in `actionsAll`; `actionConflict` marks compounds whose
sources disagree.

DEFAULT VIEW — every record is kept and loaded. A receptor page first shows
every GtoPdb-curated compound plus the MAX_OTHER_COMPOUNDS most potent other
compounds (by their best record), flagged `inDefaultView`; "Show all" loads the
rest. Every individual measurement is written to out/measurements.jsonl.gz.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import html
import re
from collections import Counter, defaultdict

from common import ETL_DIR, OUT_DIR, norm_name, read_out, record_report, write_out
from rules import UnionFind, doc_key, load_excluded, out_of_range, text_rules, unit_candidates

EXCLUDED = load_excluded(ETL_DIR / "curated" / "excluded_measurements.tsv")
# assays the non-human rule fires on although the animal phrase belongs to another assay of the same text
NOT_ANIMAL = load_excluded(ETL_DIR / "curated" / "nonhuman_rule_exceptions.tsv")
NOT_REVIEWS = load_excluded(ETL_DIR / "curated" / "not_reviews.tsv")
from s07_chembl import action_label
from s21_references import summarize

RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

MAX_OTHER_COMPOUNDS = 500
SAME_MEASUREMENT_TOLERANCE = 0.05
MAX_MEASUREMENTS_PER_RECORD = 40
SOURCE_RANK = {"GtoPdb": 0, "ChEMBL": 1, "PubChem": 2}
ACTION_RANK = [
    "Agonist", "Partial agonist", "Antagonist", "Inverse agonist",
    "Positive allosteric modulator", "Negative allosteric modulator",
    "Allosteric modulator",
]
NOT_ANNOTATED = "Not annotated"

# Names that identify a compound only inside one paper ("compound 12", "5a").
_TRIVIAL = re.compile(r"^(compound|cpd|cmpd|example|ex|analog|analogue|ligand)?\d+[a-z]{0,2}$")


def usable_name(name: str | None) -> str:
    n = norm_name(name)
    if len(n) < 4 or _TRIVIAL.match(n):
        return ""
    return n


def split_pmids(value: str | None) -> list[str]:
    if not value:
        return []
    return [p for p in re.split(r"[|,;\s]+", str(value)) if p.isdigit()]


def load_sources() -> tuple[dict[str, dict], list[dict], list[dict]]:
    """Source entries keyed by source-local id, and the normalized measurements."""
    entries: dict[str, dict] = {}
    measurements: list[dict] = []

    g = read_out("src_gtopdb.json")
    for l in g["ligands"]:
        entries[l["_id"]] = {
            "key": l["_id"], "source": "GtoPdb", "name": plain_name(l["name"]), "hasName": True,
            "inchiKey": l.get("inchiKey"), "smiles": l.get("smiles"),
            "chemblId": l.get("chemblId"), "gtopdbId": l.get("gtopdbId"),
            "names": [l["name"], l.get("innName"), *(l.get("synonyms") or [])],
            "synonyms": l.get("synonyms") or [], "ligandClass": l.get("ligandClass"),
            "gtopdbApproved": bool(l.get("isApprovedDrug")),
            "isWithdrawn": bool(l.get("isWithdrawn")),
        }
    for i in g["interactions"]:
        action = i.get("action")
        measurements.append(
            {
                "id": f"gtopdb:{i['_id']}", "source": "GtoPdb",
                "receptorId": i["receptorId"], "ligandKey": i["ligandId"],
                "assayType": i["assayType"], "typeRaw": None,
                "relation": i.get("relation") or "=",
                "valueNm": i.get("valueNm"), "pValue": i.get("pValue"),
                "action": None if action in (None, "Unknown") else action,
                "actionRaw": " / ".join(x for x in (i.get("typeRaw"), i.get("actionRaw")) if x) or None,
                # stage 3 keeps only rows whose Target Species is Human
                "species": "Homo sapiens", "speciesStated": True,
                "assayDescription": i.get("assayDescription"), "textRules": i.get("textRules"),
                "assayId": None, "docId": None,
                "pmids": split_pmids(i.get("referencePmid")), "doi": None,
                "isEndogenous": bool(i.get("isEndogenous")),
                "isPrimaryTarget": bool(i.get("isPrimaryTarget")),
                "selectivity": i.get("selectivity"),
            }
        )

    c = read_out("src_chembl.json")
    for m in c["molecules"]:
        entries[m["key"]] = {
            "key": m["key"], "source": "ChEMBL", "name": m["name"], "hasName": m["hasName"],
            "inchiKey": m.get("inchiKey"), "smiles": m.get("smiles"),
            "chemblId": m["chemblId"],
            "names": ([m["name"]] if m["hasName"] else []) + (m.get("synonyms") or []),
            "synonyms": m.get("synonyms") or [], "maxPhase": m.get("maxPhase"),
            "ligandClass": m.get("moleculeType"), "isWithdrawn": bool(m.get("isWithdrawn")),
        }
    for m in c["measurements"]:
        m["pmids"] = [m["pmid"]] if m.get("pmid") else []
        measurements.append(m)

    p = read_out("src_pubchem.json")
    for m in p["compounds"]:
        entries[m["key"]] = {
            "key": m["key"], "source": "PubChem", "name": m["name"], "hasName": m["hasName"],
            "inchiKey": m.get("inchiKey"), "smiles": m.get("smiles"),
            "pubchemCid": m["pubchemCid"],
            "names": [m["name"]] if m["hasName"] else [], "synonyms": [],
        }
    for m in p["measurements"]:
        m["pmids"] = [m["pmid"]] if m.get("pmid") else []
        measurements.append(m)

    return entries, measurements, c["mechanisms"]


def resolve_identity(entries: dict[str, dict]) -> tuple[UnionFind, dict]:
    uf = UnionFind()
    for key in entries:
        uf.add(key)
    unions = Counter()

    by_inchikey: dict[str, list[str]] = defaultdict(list)
    for key, e in entries.items():
        if e.get("inchiKey"):
            by_inchikey[e["inchiKey"]].append(key)
    for keys in by_inchikey.values():
        for other in keys[1:]:
            unions["InChIKey"] += uf.union(keys[0], other)

    for key, e in entries.items():
        if e["source"] == "GtoPdb" and e.get("chemblId"):
            other = f"chembl:{e['chemblId']}"
            if other in entries:
                unions["GtoPdb names the ChEMBL id"] += uf.union(key, other)

    # PubChem titles a compound with a ChEMBL id when that is the name its depositors gave it.
    # The two databases can still draw the structure differently (stereo layer of the InChIKey),
    # which is why the InChIKey step leaves them apart. Measured on the per-source files
    # (revision/scripts/g1_pubchem_chembl_pairs.py): where both carry a value at one receptor and
    # assay type, the values agree as often as for pairs with an identical InChIKey. They are one
    # compound; the merged compound keeps every InChIKey (otherInchiKeys).
    for key, e in entries.items():
        if e["source"] == "PubChem" and re.fullmatch(r"CHEMBL\d+", e["name"] or ""):
            other = f"chembl:{e['name']}"
            if other in entries:
                a, b = e.get("inchiKey") or "", entries[other].get("inchiKey") or ""
                kind = ("same connectivity, different stereo layer" if a[:14] == b[:14] else "different connectivity") if a != b else "identical InChIKey"
                if uf.union(key, other):
                    unions[f"PubChem titles the compound with the ChEMBL id ({kind})"] += 1

    def inchikeys_of(root: str, members: dict[str, list[str]]) -> set[str]:
        return {entries[k]["inchiKey"] for k in members[root] if entries[k].get("inchiKey")}

    by_name: dict[str, set[str]] = defaultdict(set)
    for key, e in entries.items():
        for name in e["names"]:
            n = usable_name(name)
            if n:
                by_name[n].add(key)

    blocked = []
    members: dict[str, list[str]] = defaultdict(list)
    for key in entries:
        members[uf.find(key)].append(key)
    for name, keys in sorted(by_name.items()):
        roots = sorted({uf.find(k) for k in keys})
        if len(roots) < 2:
            continue
        keys_here = set().union(*(inchikeys_of(r, members) for r in roots))
        if len(keys_here) > 1:
            blocked.append({"name": name, "entries": sorted(keys)[:6], "inchiKeys": sorted(keys_here)[:4]})
            continue
        for other in roots[1:]:
            if uf.union(roots[0], other):
                unions["normalized name, no structural conflict"] += 1
        merged_root = uf.find(roots[0])
        merged = [k for r in roots for k in members.pop(r)]
        members[merged_root] = merged
    return uf, {"unions": dict(unions), "nameCollisionsWithDifferentStructures": len(blocked),
                "nameCollisionExamples": blocked[:25]}


def canonical_ligands(entries: dict[str, dict], uf: UnionFind) -> tuple[dict[str, dict], dict[str, str]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for key, e in entries.items():
        groups[uf.find(key)].append(e)

    def order(e: dict) -> tuple:
        num = int(re.sub(r"\D", "", e["key"].split(":")[-1]) or 0)
        return (SOURCE_RANK[e["source"]], num)

    ligands: dict[str, dict] = {}
    canon_of: dict[str, str] = {}
    for members in groups.values():
        members.sort(key=order)
        head = members[0]
        named = next((m for m in members if m["hasName"]), head)
        phases = [m["maxPhase"] for m in members if m.get("maxPhase") is not None]
        gtopdb_approved = any(m.get("gtopdbApproved") for m in members)
        chembl_approved = any(p == 4 for p in phases)
        synonyms: list[str] = []
        for m in members:
            for s in [m["name"]] * (m is not named and m["hasName"]) + list(m.get("synonyms") or []):
                if s and s != named["name"] and s not in synonyms:
                    synonyms.append(s)
        doc = {
            "_id": head["key"],
            "name": named["name"],
            "inchiKey": next((m["inchiKey"] for m in members if m.get("inchiKey")), None),
            # structures of merged members that differ from the one shown (the source in brackets)
            "otherInchiKeys": sorted({f"{m['inchiKey']} ({m['source']})" for m in members if m.get("inchiKey")}
                                     - {next((f"{m['inchiKey']} ({m['source']})" for m in members if m.get("inchiKey")), None)}),
            "smiles": next((m["smiles"] for m in members if m.get("smiles")), None),
            "gtopdbIds": [m["gtopdbId"] for m in members if m["source"] == "GtoPdb"],
            "chemblIds": [m["chemblId"] for m in members if m["source"] == "ChEMBL"],
            "pubchemCids": [m["pubchemCid"] for m in members if m["source"] == "PubChem"],
            "gtopdbId": next((m["gtopdbId"] for m in members if m["source"] == "GtoPdb"), None),
            "chemblId": next((m["chemblId"] for m in members if m["source"] == "ChEMBL"), None)
            or next((m["chemblId"] for m in members if m.get("chemblId")), None),
            "pubchemCid": next((m["pubchemCid"] for m in members if m["source"] == "PubChem"), None),
            "ligandClass": next((m["ligandClass"] for m in members if m.get("ligandClass")), None),
            "synonyms": synonyms[:12],
            "sources": sorted({m["source"] for m in members}, key=SOURCE_RANK.get),
            "source": head["source"],
            "maxPhase": max(phases) if phases else None,
            "gtopdbApproved": gtopdb_approved if any(m["source"] == "GtoPdb" for m in members) else None,
            "chemblApproved": chembl_approved if phases or any(m["source"] == "ChEMBL" for m in members) else None,
            "isApprovedDrug": gtopdb_approved or chembl_approved,
            "approvalSources": [s for s, ok in (("GtoPdb", gtopdb_approved), ("ChEMBL max_phase 4", chembl_approved)) if ok],
            # the record behind each approved flag, so the flag can be checked at its source
            "approvalRefs": [
                {"source": "GtoPdb", "basis": "approved flag", "id": m["gtopdbId"],
                 "url": f"https://www.guidetopharmacology.org/GRAC/LigandDisplayForward?ligandId={m['gtopdbId']}"}
                for m in members if m.get("gtopdbApproved")
            ] + [
                {"source": "ChEMBL", "basis": "max_phase 4", "id": m["chemblId"],
                 "url": f"https://www.ebi.ac.uk/chembl/explore/compound/{m['chemblId']}"}
                for m in members if m.get("maxPhase") == 4
            ],
            "isWithdrawn": any(m.get("isWithdrawn") for m in members),
        }
        ligands[doc["_id"]] = doc
        for m in members:
            canon_of[m["key"]] = doc["_id"]
    return ligands, canon_of


UNIT_MIN = 10
UNIT_SHARE = 0.5


def plain_name(name: str) -> str:
    """GtoPdb writes names with HTML markup and entities ([<sup>3</sup>H], &beta;).
    The site shows plain text: tags are dropped, entities become their characters."""
    return html.unescape(re.sub(r"</?(?:sup|sub|i|small|b|em)>", "", name or "")).strip()


def collapse_same_measurement(group: list[dict]) -> tuple[list[dict], Counter]:
    """Drop cross-database copies of one measurement.

    Two measurements of one receptor, compound and assay type that come from
    DIFFERENT databases and agree within SAME_MEASUREMENT_TOLERANCE are one
    measurement when
      (a) they cite the same PubMed id; or
      (b) one of them carries no publication of its own (no PMID, DOI or
          patent): a PubChem deposit by BindingDB next to ChEMBL's import of
          the same BindingDB patent record is the common case.
    Two values that agree but cite different publications stay separate.
    """
    group.sort(key=lambda m: (SOURCE_RANK[m["source"]], m["id"]))
    kept: list[dict] = []
    copies: Counter = Counter()

    def unpublished(m: dict) -> bool:
        return not (m["pmids"] or m.get("doi") or m.get("patentId"))

    for m in group:
        twin, why = None, None
        if m.get("pValue") is not None:
            for k in kept:
                if k["source"] == m["source"] or k.get("pValue") is None:
                    continue
                if abs(k["pValue"] - m["pValue"]) > SAME_MEASUREMENT_TOLERANCE + 1e-9:
                    continue
                if set(k["pmids"]) & set(m["pmids"]):
                    twin, why = k, "same PubMed id"
                    break
                if unpublished(m) or unpublished(k):
                    twin, why = k, "same value, one copy without a publication"
                    break
        if twin is None:
            kept.append(m)
        else:
            twin.setdefault("alsoReportedBy", []).append({"source": m["source"], "id": m["id"]})
            copies[why] += 1
    return kept, copies


def pick_representative(members: list[dict]) -> dict:
    quantitative = [m for m in members if m.get("pValue") is not None]
    if not quantitative:
        return members[0]
    curated = [m for m in quantitative if m["source"] == "GtoPdb"]
    pool = curated or [m for m in quantitative if not m.get("fromReview")] or quantitative
    pool = sorted(pool, key=lambda m: (m["pValue"], m["id"]))
    return pool[(len(pool) - 1) // 2]


def most_frequent(actions: list[str]) -> str:
    counts = Counter(actions)
    top = max(counts.values())
    tied = [a for a, n in counts.items() if n == top]
    return min(tied, key=lambda a: (ACTION_RANK.index(a) if a in ACTION_RANK else 99, a))


def resolve_action(annotations: list[tuple[str, str]]) -> tuple[str, str | None, list[dict], bool]:
    """annotations: (level, action). Returns action, its level, all, conflict."""
    by_level: dict[str, list[str]] = defaultdict(list)
    for level, action in annotations:
        by_level[level].append(action)
    all_rows = [
        {"source": level, "action": a, "n": n}
        for level in ("GtoPdb", "ChEMBL mechanism", "ChEMBL activity")
        for a, n in Counter(by_level.get(level, [])).most_common()
    ]
    conflict = len({a for _, a in annotations}) > 1
    for level in ("GtoPdb", "ChEMBL mechanism", "ChEMBL activity"):
        if by_level.get(level):
            return most_frequent(by_level[level]), level, all_rows, conflict
    return NOT_ANNOTATED, None, all_rows, False


def source_record(m: dict, ligand: dict) -> tuple[str, str | None]:
    """Human-readable id of the source record and a URL that resolves to it."""
    if m["source"] == "ChEMBL":
        act = m["id"].split(":")[1]
        return (f"ChEMBL activity {act} · assay {m['assayId']} · document {m['docId']}",
                f"https://www.ebi.ac.uk/chembl/api/data/activity/{act}.json")
    if m["source"] == "PubChem":
        return (f"PubChem AID {m['aid']} · SID {m['sid']}",
                f"https://pubchem.ncbi.nlm.nih.gov/bioassay/{m['aid']}#sid={m['sid']}")
    lid = m["ligandKey"].split(":")[1]
    return (f"GtoPdb ligand {lid}",
            f"https://www.guidetopharmacology.org/GRAC/LigandDisplayForward?ligandId={lid}")


def main() -> None:
    print("=== Helix7 ETL stage 20: merge ligand sources ===")
    receptors = read_out("receptors.json")
    receptor_by_id = {r["_id"]: r for r in receptors}
    entries, measurements, mechanisms = load_sources()

    pre = {
        "compoundEntries": dict(Counter(e["source"] for e in entries.values())),
        "measurements": dict(Counter(m["source"] for m in measurements)),
        "quantitativeMeasurements": dict(
            Counter(m["source"] for m in measurements if m.get("pValue") is not None)
        ),
    }
    print(f"· before merging: entries {pre['compoundEntries']}, measurements {pre['measurements']}")

    # Mechanism-only drugs (no measurement in the kept set) still need an entry.
    mech_by_pair: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for mech in mechanisms:
        key = f"chembl:{mech['chemblId']}"
        if key not in entries:
            entries[key] = {
                "key": key, "source": "ChEMBL", "name": mech["name"] or mech["chemblId"],
                "hasName": bool(mech["name"]), "inchiKey": mech.get("inchiKey"), "smiles": None,
                "chemblId": mech["chemblId"], "names": [mech["name"]] if mech["name"] else [],
                "synonyms": [], "maxPhase": mech.get("maxPhase"), "mechanismOnly": True,
            }
        mech_by_pair[(mech["receptorId"], key)].append(mech)

    uf, identity = resolve_identity(entries)
    ligands, canon_of = canonical_ligands(entries, uf)
    multi = {
        "severalGtoPdbLigands": sum(1 for l in ligands.values() if len(l["gtopdbIds"]) > 1),
        "severalChemblMolecules": sum(1 for l in ligands.values() if len(l["chemblIds"]) > 1),
        "severalPubchemCids": sum(1 for l in ligands.values() if len(l["pubchemCids"]) > 1),
    }
    print(f"· {len(entries)} source entries -> {len(ligands)} compounds; unions {identity['unions']}")

    # ---- secondary reports ---------------------------------------------------
    # PubMed's publication type says which cited papers are reviews. A value a
    # review quotes is a secondary report. It is kept and flagged, EXCEPT when
    # the assay record also does not state where the receptor came from: then
    # neither the primary paper nor the species is traceable, and the value is
    # withheld (listed in out/review_withheld.tsv, counted in the manifest).
    pub = summarize(sorted({p for m in measurements for p in m["pmids"] if re.fullmatch(r"[1-9]\d{0,8}", p)}, key=int))
    reviews = {p for p, v in pub.items() if v and "Review" in (v.get("pubTypes") or [])}
    # PubMed tags some primary reports as reviews; the ones found by reading are listed with the reason
    reviews -= set(NOT_REVIEWS)
    review_withheld: list[dict] = []
    kept_measurements: list[dict] = []
    nonhuman_withheld: list[tuple[dict, str]] = []
    range_withheld: list[dict] = []
    curated_withheld: list[dict] = []
    species_relabeled = Counter()
    state_stated = Counter()
    for m in measurements:
        m["fromReview"] = any(p in reviews for p in m["pmids"])
        # the source stage evaluated the rules on the whole assay text; a
        # measurement without that (the pinned GtoPdb snapshot) is read here
        tr = m.get("textRules") or text_rules(m.get("assayDescription"))
        animal = None if m.get("assayId") in NOT_ANIMAL else tr["nonhuman"]
        state = tr["receptorState"]
        if state:
            m["receptorState"] = state
        named = tr["speciesInText"]
        # GtoPdb curates the species of each interaction itself, so its label stands.
        if named and m.get("species") == "Homo sapiens" and m["source"] != "GtoPdb" and not animal:
            # the text names another species and never human: the human label
            # rests on the database's target assignment alone, and the page says so
            m["speciesWasStated"] = bool(m.get("speciesStated"))
            m["speciesStated"] = False
            m["speciesInText"] = named
        if m["id"] in EXCLUDED:
            curated_withheld.append(m)
        elif out_of_range(m.get("valueNm")):
            range_withheld.append(m)
        elif animal:
            nonhuman_withheld.append((m, animal))
        elif m["fromReview"] and not m.get("speciesStated") and m.get("valueNm") is not None:
            review_withheld.append(m)
        else:
            kept_measurements.append(m)
    measurements = kept_measurements
    for m in measurements:
        if m.get("receptorState"):
            state_stated[m["receptorState"]] += 1
        if m.get("speciesInText"):
            species_relabeled["measurements"] += 1
            species_relabeled["previouslyMarkedStated"] += int(m.pop("speciesWasStated", False))
    with (OUT_DIR / "nonhuman_withheld.tsv").open("w") as fh:
        fh.write("measurement_id\treceptor_id\tcompound_key\tassay_type\tvalue_nM\treason\tassay_id\tassay_description\n")
        for m, why in nonhuman_withheld:
            fh.write("\t".join(str(x) for x in (m["id"], m["receptorId"], m["ligandKey"], m["assayType"], m["valueNm"], why,
                                                m.get("assayId"), (m.get("assayDescription") or "").replace("\t", " "))) + "\n")
    print(f"· {len(nonhuman_withheld)} values withheld: the assay text gives an animal tissue or receptor and never names human "
          f"({len({m.get('assayId') for m, _ in nonhuman_withheld})} assays)")
    with (OUT_DIR / "review_withheld.tsv").open("w") as fh:
        fh.write("measurement_id\treceptor_id\tcompound_key\tassay_type\tvalue_nM\tpmid\tassay_id\tassay_description\n")
        for m in review_withheld:
            fh.write("\t".join(str(x) for x in (m["id"], m["receptorId"], m["ligandKey"], m["assayType"], m["valueNm"],
                                                ",".join(m["pmids"]), m.get("assayId"), m.get("assayDescription"))) + "\n")
    print(f"· {len(review_withheld)} values withheld: cited from a review and the receptor's origin is not stated")
    with (OUT_DIR / "range_withheld.tsv").open("w") as fh:
        fh.write("measurement_id\treceptor_id\tcompound_key\tassay_type\tvalue_nM\tsource\tassay_id\n")
        for m in range_withheld:
            fh.write("\t".join(str(x) for x in (m["id"], m["receptorId"], m["ligandKey"], m["assayType"], m["valueNm"],
                                                m["source"], m.get("assayId"))) + "\n")
    print(f"· {len(range_withheld)} values withheld: not above 0, or outside 1 fM to 1 M")
    print(f"· species shown as not stated for {species_relabeled['measurements']} measurements whose text names another species; "
          f"receptor state stated in {sum(state_stated.values())} measurements")

    # ---- group measurements ---------------------------------------------------
    by_triple: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for m in measurements:
        if m["receptorId"] not in receptor_by_id:
            continue
        m["ligandId"] = canon_of[m["ligandKey"]]
        by_triple[(m["receptorId"], m["ligandId"], m["assayType"])].append(m)

    copies_by_rule: Counter = Counter()
    for key in list(by_triple):
        by_triple[key], copies = collapse_same_measurement(by_triple[key])
        copies_by_rule.update(copies)
    copies_total = sum(copies_by_rule.values())
    print(f"· {copies_total} cross-database copies of the same measurement collapsed: {dict(copies_by_rule)}")

    # ---- documents reporting in the wrong unit ---------------------------------
    # A document is the publication behind a measurement (PubMed ids, else DOI,
    # else patent, else the source's document id). Within one receptor and assay
    # type, a document's value for a compound is a unit-outlier candidate when at
    # least two other documents report that compound within 1 log unit of each
    # other and this document lies 3 or 6 (+-0.15) log units from their median:
    # the signature of nM entered as uM or mM. One candidate proves nothing. A
    # document with >= UNIT_MIN candidates that are >= UNIT_SHARE of its
    # comparable values at that receptor is withheld there, whole.
    comparable, shifted, candidates = unit_candidates(by_triple)
    unit_docs = {k for k, n in shifted.items() if n >= UNIT_MIN and n >= UNIT_SHARE * comparable[k]}
    unit_withheld = 0
    with (OUT_DIR / "unit_withheld.tsv").open("w") as fh:
        fh.write("measurement_id\treceptor_id\tcompound_id\tassay_type\tvalue_nM\tdocument\n")
        for (rid, lid, t) in list(by_triple):
            keep = []
            for m in by_triple[(rid, lid, t)]:
                if (doc_key(m), rid, t) in unit_docs:
                    unit_withheld += 1
                    fh.write(f"{m['id']}\t{rid}\t{lid}\t{t}\t{m.get('valueNm')}\t{doc_key(m)}\n")
                else:
                    keep.append(m)
            if keep:
                by_triple[(rid, lid, t)] = keep
            else:
                del by_triple[(rid, lid, t)]
    unit_report = [
        {"document": d, "receptorId": rid, "assayType": t, "candidates": shifted[(d, rid, t)], "comparable": comparable[(d, rid, t)]}
        for (d, rid, t) in sorted(unit_docs)
    ]
    print(f"· {unit_withheld} values withheld from {len(unit_docs)} document-receptor sets reporting 10^3 or 10^6 off: {unit_report}")
    # An isolated candidate proves nothing and stays, but the page says what was seen.
    isolated = 0
    for (d, rid, lid, t), (delta, n_docs) in candidates.items():
        if (d, rid, t) in unit_docs:
            continue
        isolated += 1
        for m in by_triple.get((rid, lid, t), []):
            if doc_key(m) == d:
                m["differsFromOthers"] = {"log10": delta, "otherDocuments": n_docs}
    print(f"  unit-outlier candidates left in place and flagged (isolated): {isolated}")

    # ---- actions per receptor-compound pair ----------------------------------
    annotations: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for (rid, lid, _), members in by_triple.items():
        for m in members:
            if m.get("action"):
                level = "GtoPdb" if m["source"] == "GtoPdb" else "ChEMBL activity"
                annotations[(rid, lid)].append((level, m["action"]))
    mech_pairs: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for (rid, key), rows in mech_by_pair.items():
        lid = canon_of[key]
        mech_pairs[(rid, lid)].extend(rows)
        for mech in rows:
            if mech.get("action"):
                annotations[(rid, lid)].append(("ChEMBL mechanism", mech["action"]))

    # ---- one record per receptor, compound, assay type -------------------------
    records_by_receptor: dict[str, list[dict]] = defaultdict(list)
    all_pairs = {(rid, lid) for (rid, lid, _) in by_triple} | set(mech_pairs)
    resolved_action = {pair: resolve_action(annotations.get(pair, [])) for pair in all_pairs}

    def make_record(rid: str, lid: str, assay_type: str, members: list[dict]) -> dict:
        rec = receptor_by_id[rid]
        lig = ligands[lid]
        rep = pick_representative(members)
        quant = sorted(m["pValue"] for m in members if m.get("pValue") is not None)
        docs = {tuple(m["pmids"]) or m.get("doi") or m.get("docId") or m.get("assayId") or m["id"] for m in members}
        action, action_source, actions_all, conflict = resolved_action[(rid, lid)]
        record_id, record_url = source_record(rep, lig)
        return {
            "_id": hashlib.sha1(f"{rid}|{lid}|{assay_type}".encode()).hexdigest()[:20],
            "receptorId": rid,
            "receptorUniprot": rec["uniprot"],
            "receptorGene": rec["gene"],
            "ligandId": lid,
            "ligandName": lig["name"],
            "action": action,
            "actionSource": action_source,
            "actionsAll": actions_all,
            "actionConflict": conflict,
            "assayType": assay_type,
            "valueNm": rep.get("valueNm"),
            "pValue": rep.get("pValue"),
            "relation": rep.get("relation") or "=",
            "nMeasurements": len(members),
            "nQuantitative": len(quant),
            "nDocuments": len(docs),
            "pMin": quant[0] if quant else None,
            "pMax": quant[-1] if quant else None,
            "species": rep.get("species"),
            "speciesStated": bool(rep.get("speciesStated")),
            "speciesInText": rep.get("speciesInText"),
            "receptorState": rep.get("receptorState"),
            "receptorStates": sorted({m["receptorState"] for m in members if m.get("receptorState")}),
            "approvalRefs": lig["approvalRefs"],
            "assayDescription": rep.get("assayDescription"),
            "cellType": rep.get("cellType"),
            "tissue": rep.get("tissue"),
            "source": rep["source"],
            "sources": sorted({m["source"] for m in members}
                              | {c["source"] for m in members for c in m.get("alsoReportedBy", [])},
                              key=SOURCE_RANK.get),
            "sourceRecordId": record_id,
            "sourceUrl": record_url,
            "measurementId": rep["id"],
            "assayId": rep.get("assayId"),
            "docId": rep.get("docId"),
            "referencePmids": rep["pmids"],
            "referencePmid": rep["pmids"][0] if rep["pmids"] else None,
            "referenceDoi": rep.get("doi"),
            "referencePatent": rep.get("patentId"),
            "referenceYear": rep.get("year"),
            "isApprovedDrug": lig["isApprovedDrug"],
            "isEndogenous": any(m.get("isEndogenous") for m in members),
            "isPrimaryTarget": any(m.get("isPrimaryTarget") for m in members),
            "selectivity": next((m["selectivity"] for m in members if m.get("selectivity")), None),
            "measurements": [
                {
                    "id": m["id"], "source": m["source"], "pValue": m.get("pValue"),
                    "valueNm": m.get("valueNm"), "pmids": m["pmids"], "doi": m.get("doi"),
                    "patentId": m.get("patentId"), "docId": m.get("docId"),
                    "assayId": m.get("assayId"), "species": m.get("species"),
                    "speciesStated": bool(m.get("speciesStated")), "year": m.get("year"),
                    "speciesInText": m.get("speciesInText"), "receptorState": m.get("receptorState"),
                    "differsFromOthers": m.get("differsFromOthers"),
                    "fromReview": bool(m.get("fromReview")), "alsoReportedBy": m.get("alsoReportedBy"),
                }
                for m in sorted(members, key=lambda m: (-(m.get("pValue") or -1), m["id"]))[:MAX_MEASUREMENTS_PER_RECORD]
            ],
        }

    for (rid, lid, assay_type), members in by_triple.items():
        records_by_receptor[rid].append(make_record(rid, lid, assay_type, members))

    # Curated mechanisms with no measurement become a qualitative record.
    measured_pairs = {(rid, lid) for (rid, lid, _) in by_triple}
    mechanism_only = 0
    for (rid, lid), rows in mech_pairs.items():
        if (rid, lid) in measured_pairs:
            continue
        mech = rows[0]
        rec = receptor_by_id[rid]
        action, action_source, actions_all, conflict = resolved_action[(rid, lid)]
        records_by_receptor[rid].append(
            {
                "_id": hashlib.sha1(f"{rid}|{lid}|Mechanism".encode()).hexdigest()[:20],
                "receptorId": rid, "receptorUniprot": rec["uniprot"], "receptorGene": rec["gene"],
                "ligandId": lid, "ligandName": ligands[lid]["name"],
                "action": action, "actionSource": action_source, "actionsAll": actions_all,
                "actionConflict": conflict, "assayType": "Mechanism",
                "valueNm": None, "pValue": None, "relation": None,
                "nMeasurements": 0, "nQuantitative": 0, "nDocuments": 0, "pMin": None, "pMax": None,
                "species": "Homo sapiens", "speciesStated": True,
                "assayDescription": mech["mechanism"], "source": "ChEMBL", "sources": ["ChEMBL"],
                "sourceRecordId": f"ChEMBL mechanism {mech['mecId']} · target {mech['targetChemblId']} ({mech['targetType'].lower()})",
                "sourceUrl": f"https://www.ebi.ac.uk/chembl/api/data/mechanism/{mech['mecId']}.json",
                "measurementId": None, "referencePmids": [], "referencePmid": None,
                "isApprovedDrug": ligands[lid]["isApprovedDrug"],
                "approvalRefs": ligands[lid]["approvalRefs"], "measurements": [],
            }
        )
        mechanism_only += 1

    # ---- default view ---------------------------------------------------------
    # Every record is kept and loaded. `inDefaultView` only decides what a
    # receptor page shows before the reader asks for all of it.
    bioactivities: list[dict] = []
    beyond_cap_records = beyond_cap_compounds = 0
    for rid, records in records_by_receptor.items():
        best: dict[str, float] = defaultdict(lambda: -1.0)
        curated: set[str] = set()
        for rec in records:
            best[rec["ligandId"]] = max(best[rec["ligandId"]], rec["pValue"] or -1.0)
            if "GtoPdb" in rec["sources"] or rec["assayType"] == "Mechanism":
                curated.add(rec["ligandId"])
        others = sorted((l for l in best if l not in curated), key=lambda l: (-best[l], l))
        keep = curated | set(others[:MAX_OTHER_COMPOUNDS])
        beyond_cap_compounds += len(others) - min(len(others), MAX_OTHER_COMPOUNDS)
        for rec in records:
            rec["inDefaultView"] = rec["ligandId"] in keep
            beyond_cap_records += not rec["inDefaultView"]
            bioactivities.append(rec)

    # ---- reference policy ------------------------------------------------------
    def has_reference(rec: dict) -> bool:
        return bool(rec.get("referencePmids") or rec.get("referenceDoi") or rec.get("referencePatent"))

    withheld = [r for r in bioactivities if r["valueNm"] is not None and not has_reference(r) and not r.get("sourceRecordId")]
    withheld_ids = {r["_id"] for r in withheld}
    bioactivities = [r for r in bioactivities if r["_id"] not in withheld_ids]

    used = {b["ligandId"] for b in bioactivities}
    ligand_docs = [ligands[l] for l in sorted(used)]

    # ---- per-receptor rollups --------------------------------------------------
    per_lig: dict[str, set] = defaultdict(set)
    approved: dict[str, dict[str, set]] = defaultdict(lambda: defaultdict(set))
    approved_any_record: dict[str, set] = defaultdict(set)
    for b in bioactivities:
        rid, lid = b["receptorId"], b["ligandId"]
        per_lig[rid].add(lid)
        lig = ligands[lid]
        if not lig["isApprovedDrug"]:
            continue
        approved_any_record[rid].add(lid)
        if "GtoPdb" in b["sources"] and lig["gtopdbApproved"]:
            approved[rid][lid].add("GtoPdb interaction")
    for (rid, lid), rows in mech_pairs.items():
        if ligands[lid]["isApprovedDrug"] and lid in per_lig.get(rid, ()):
            approved[rid][lid].add("ChEMBL drug mechanism")
    for r in receptors:
        rid = r["_id"]
        r["ligandCount"] = len(per_lig.get(rid, ()))
        drugs = approved.get(rid, {})
        r["approvedDrugCount"] = len(drugs)
        r["approvedDrugs"] = sorted(
            ({"ligandId": lid, "name": ligands[lid]["name"], "basis": sorted(basis)} for lid, basis in drugs.items()),
            key=lambda d: d["name"].lower(),
        )
        r["approvedCompoundsWithAnyRecord"] = len(approved_any_record.get(rid, ()))

    # ---- uncapped measurement table (download, audit, variability analysis) ----
    n_meas = 0
    with gzip.open(OUT_DIR / "measurements.jsonl.gz", "wt", encoding="utf-8") as fh:
        for (rid, lid, assay_type), members in sorted(by_triple.items()):
            for m in members:
                row = {k: v for k, v in m.items() if k not in ("ligandKey", "textRules")}
                row["ligandName"] = ligands[lid]["name"]
                row["receptorGene"] = receptor_by_id[rid]["gene"]
                fh.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
                n_meas += 1

    conflicts = [(pair, v) for pair, v in resolved_action.items() if v[3]]
    gtopdb_vs_chembl = sum(
        1 for _, v in conflicts
        if {a["source"] for a in v[2]} >= {"GtoPdb"} and any(a["source"].startswith("ChEMBL") for a in v[2])
    )
    report = {
        "beforeMerge": pre,
        "identity": identity,
        "compoundsAfterIdentity": len(ligands),
        "compoundsWithSeveralEntriesOfOneSource": multi,
        "withheldByReadingTheSourceRecord": [{"id": m["id"], "reason": EXCLUDED[m["id"]]} for m in curated_withheld],
        "flaggedDiffersFromOtherDocuments": isolated,
        "curatedRuleExceptions": {"nonHumanRuleAssays": sorted(NOT_ANIMAL), "notReviews": sorted(NOT_REVIEWS)},
        "withheldReviewValuesWithoutStatedOrigin": len(review_withheld),
        "withheldNonHumanSource": dict(Counter(why for _, why in nonhuman_withheld)),
        "withheldNonHumanSourceAssays": len({m.get("assayId") for m, _ in nonhuman_withheld}),
        "measurementsCitedFromAReview": sum(1 for m in measurements if m["fromReview"]),
        "withheldValuesOutOfRange": len(range_withheld),
        "speciesShownAsNotStated": dict(species_relabeled),
        "measurementsWithStatedReceptorState": dict(state_stated),
        "withheldUnitShiftedDocuments": unit_report,
        "withheldUnitShiftedValues": unit_withheld,
        "unitOutlierCandidatesLeftInPlace": sum(n for k, n in shifted.items() if k not in unit_docs),
        "crossDatabaseCopiesCollapsed": copies_total,
        "crossDatabaseCopiesByRule": dict(copies_by_rule),
        "independentMeasurements": n_meas,
        "recordsOutsideDefaultView": beyond_cap_records,
        "compoundReceptorPairsOutsideDefaultView": beyond_cap_compounds,
        "defaultViewOtherCompoundsPerReceptor": MAX_OTHER_COMPOUNDS,
        "mechanismOnlyRecords": mechanism_only,
        "recordsWithheldNoReferenceNoSourceId": len(withheld),
        "records": len(bioactivities),
        "compounds": len(ligand_docs),
        "compoundsBySources": dict(Counter(" + ".join(l["sources"]) for l in ligand_docs)),
        "recordsByRepresentativeSource": dict(Counter(b["source"] for b in bioactivities)),
        "actionConflictPairs": len(conflicts),
        "actionConflictGtoPdbVsChEMBL": gtopdb_vs_chembl,
        "actionBySource": dict(Counter(v[1] or NOT_ANNOTATED for v in resolved_action.values())),
    }
    record_report("merge", report)
    print(f"· {len(bioactivities)} records, {len(ligand_docs)} compounds ({beyond_cap_records} records outside the default page view)")
    print(f"· action source per receptor-compound pair: {report['actionBySource']}")

    write_out("receptors.json", receptors)
    write_out("ligands.json", ligand_docs)
    write_out("bioactivities.json", bioactivities)


if __name__ == "__main__":
    main()
