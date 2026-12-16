"""Measurement-level rules of the merge stage (stage 20).

Each rule is a pure function of one measurement's fields, so it can be read,
tested and sampled on its own. Counts and lists are written by stage 20.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

# ---- values that cannot be a concentration --------------------------------------
# A stored value must be above 0 and between 1 fM (1e-6 nM) and 1 M (1e9 nM).
# 0 has no logarithm, and nothing outside that span is a measurable affinity or
# potency; such a value is a data-entry artifact of the source and is withheld.
RANGE_MIN_NM = 1e-6
RANGE_MAX_NM = 1e9


def out_of_range(value_nm: float | None) -> bool:
    return value_nm is not None and not (RANGE_MIN_NM <= value_nm <= RANGE_MAX_NM)


# ---- receptor state stated by the assay -------------------------------------------
# Some binding assays resolve two affinity states of one receptor (for the
# dopamine D2 receptor these are known as D2High and D2Low). The state is stored
# only when the assay description words it as a state or site of the receptor.
_STATE = re.compile(r"\b(high|low)[- ]affinity (?:state|site|binding site)s?\b", re.I)


def receptor_state(description: str | None) -> str | None:
    m = _STATE.search(description or "")
    return f"{m.group(1).lower()}-affinity state" if m else None


# ---- species named in the text ----------------------------------------------------
# When the description names an animal and never names human, the human label
# comes from the database's target assignment, not from the assay text.
_ANIMAL = re.compile(r"\b(rat|rats|mouse|mice|murine|bovine|porcine|pig|guinea[- ]pig|rabbit|monkey|rhesus|"
                     r"cynomolgus|dog|canine|hamster|calf|sheep|chicken|zebrafish)\b", re.I)


def species_in_text(description: str | None) -> str | None:
    d = description or ""
    if "human" in d.lower() or "homo sapiens" in d.lower():
        return None
    m = _ANIMAL.search(d)
    return m.group(1).lower() if m else None


# ---- assays on a non-human receptor filed under the human target ---------------
# ChEMBL files some assays under the human target although the description gives
# an animal tissue or an animal receptor as the source. A measurement is withheld
# when its assay description (a) does not name human anywhere and (b) names an
# animal tissue ("rat cortex", "porcine striatal membrane") or an animal receptor
# ("expressing rat 5-HT7 receptors"). An animal CELL LINE expressing the receptor
# ("RH7777 rat hepatoma cells expressing LPA3") is not a reason: the receptor
# there can be the human one.
_SP = r"(?:rat|rats|mouse|mice|murine|bovine|porcine|pig|guinea[- ]pig|rabbit|monkey|rhesus|cynomolgus|dog|canine|calf|sheep|chicken)"
_TISSUE = (r"(?:whole |fore|mid|hind)?(?:brain|cortex|cortical|cerebral|striat\w+|cerebell\w+|hippocamp\w+|hypothalam\w+"
           r"|membranes?|synaptosom\w+|liver|heart|lung|ileum|vas deferens|aorta|tissue|spleen|kidney|uterus|bladder"
           r"|atri\w+|spinal cord|pituitary|platelets?|colon|stomach|trachea\w*|retina|caudate\w*|thalam\w+|neostriat\w+"
           r"|ventricle|jejunum|duoden\w+|adipocytes?|neutrophils?)")
_CELL_WORD = r"(?:hepatoma|NIH[\w/-]*|3T3|fibroblasts?|MDC|basophil\w*|L[- ]cells?|Y3|myeloma|glioma|neuroblastoma|cells?|cell[- ]line)"
NONHUMAN_TISSUE = re.compile(rf"\b{_SP}\s+{_TISSUE}\b|\b{_TISSUE}\s+of\s+{_SP}\b", re.I)
NONHUMAN_RECEPTOR = re.compile(
    rf"\b{_SP}\s+(?!{_CELL_WORD}\b)(?:recombinant\s+|cloned\s+)?[A-Za-z0-9α-ωµ/\-]+(?:\s+[A-Za-z0-9α-ωµ/\-]+){{0,3}}\s+receptor", re.I)
NAMES_HUMAN = re.compile(r"\b[Hh]uman\b|\bHUMAN\b|\bh[A-Z][A-Za-z0-9-]+|\bh[0-9]|Homo sapiens")


def nonhuman_source(description: str | None) -> str | None:
    d = description or ""
    if not d or NAMES_HUMAN.search(d):
        return None
    if NONHUMAN_TISSUE.search(d):
        return "animal tissue"
    if NONHUMAN_RECEPTOR.search(d):
        return "animal receptor"
    return None


# ---- unit-outlier candidates ---------------------------------------------------
def doc_key(m: dict) -> str:
    """The publication behind a measurement: PubMed ids, else DOI, else patent, else the source's document id."""
    return ",".join(sorted(m["pmids"])) or m.get("doi") or m.get("patentId") or m.get("docId") or m["id"]


def unit_candidates(by_triple: dict) -> tuple[Counter, Counter, dict]:
    """Within one receptor, compound and assay type, a document's value is a
    unit-outlier candidate when at least two other documents report within 1 log
    unit of each other and this document lies 3 or 6 (+-0.15) log units from
    their median. Returns the comparable and candidate counts per (document,
    receptor, assay type), and each candidate with its signed difference."""
    comparable: Counter = Counter()
    shifted: Counter = Counter()
    candidates: dict = {}
    for (rid, lid, t), members in by_triple.items():
        per_doc: dict[str, list[float]] = defaultdict(list)
        for m in members:
            if m.get("pValue") is not None:
                per_doc[doc_key(m)].append(m["pValue"])
        if len(per_doc) < 3:
            continue
        med = {d: sorted(v)[(len(v) - 1) // 2] for d, v in per_doc.items()}
        for d in per_doc:
            rest = sorted(x for k, x in med.items() if k != d)
            if rest[-1] - rest[0] > 1.0:
                continue
            comparable[(d, rid, t)] += 1
            signed = med[d] - rest[(len(rest) - 1) // 2]
            if abs(abs(signed) - 3) <= 0.15 or abs(abs(signed) - 6) <= 0.15:
                shifted[(d, rid, t)] += 1
                candidates[(d, rid, lid, t)] = (round(signed, 2), len(rest))
    return comparable, shifted, candidates


# ---- values removed after reading the source record ------------------------------
def load_excluded(path) -> dict[str, str]:
    """measurement id -> reason, from etl/curated/excluded_measurements.tsv."""
    out: dict[str, str] = {}
    for line in open(path, encoding="utf-8"):
        if line.strip() and not line.startswith(("#", "measurement_id", "assay_id", "pmid\t")):
            mid, reason = line.rstrip("\n").split("\t")[:2]
            out[mid] = reason
    return out


def text_rules(description: str | None) -> dict:
    """Every text rule, evaluated on the WHOLE assay text. The source stages call
    this before they shorten the text for storage: a rule that reads only the
    stored excerpt misses a species named further down."""
    return {"nonhuman": nonhuman_source(description), "speciesInText": species_in_text(description),
            "receptorState": receptor_state(description)}


# ---- compound identity ---------------------------------------------------------
class UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, x: str) -> None:
        self.parent.setdefault(x, x)

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        self.parent[max(ra, rb)] = min(ra, rb)
        return True
