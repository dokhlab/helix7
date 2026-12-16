"""Stage 9 — G-protein coupling, read from the GproteinDb coupling browser.

Source: https://gproteindb.org/signprot/couplings (GproteinDb, the G-protein
side of GPCRdb). The page holds one table row per receptor and per dataset:

  * ``GtoPdb``     — the Guide to PHARMACOLOGY transducer annotation (primary
                     and secondary families, "annotated from literature"),
                     with the GtoPdb target id and, where GproteinDb lists
                     them, the papers behind it;
  * a laboratory dataset (Inoue, Bouvier, Lambert, Martemyanov, Roth), one row
    per biosensor and ligand condition, with the paper's DOI and the rank order
    of the four G-protein families in that experiment;
  * ``GproteinDb`` — GproteinDb's own merge of the rows above.

Helix7 stores every GtoPdb and laboratory row as it stands and derives nothing:
``gProteinCoupling`` is the GtoPdb annotation (rank 1' = primary, 2' =
secondary), and ``couplingEvidence`` is the list of laboratory rows. The merged
``GproteinDb`` rows are not stored, because they are a second-hand summary of
rows already kept. A receptor with no row in the table gets no coupling, and
the site says so; nothing is entered by hand.

The page is HTML, not a documented service, so the parse is strict: the header
must name the columns this stage reads at the positions it reads them, or the
stage stops. There is no fallback table.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from collections import Counter

from common import fetch_text, read_out, record_report, record_source, write_out

URL = "https://gproteindb.org/signprot/couplings"
FAMILIES = ["Gs", "Gi/o", "Gq/11", "G12/13"]
RANK = {"1'": 1, "2'": 2, "3'": 3, "4'": 4}

# Column positions in a 68-cell body row, checked against the header below.
COL = {"uniprot": 1, "gtopdb": 3, "gpcrdb": 4, "lab": 8, "biosensor": 9, "ref": 12,
       "ligand": 13, "phys": 14, "primary": 19, "rank0": 21, "parameter": 29}
EXPECTED_ROW_CELLS = 68
# The last header row, tags stripped, must contain these labels in this order.
HEADER_ORDER = ["Gene", "GtoPdb", "GPCRdb", "Rec. family", "Cl", "Other", "Lab", "Biosensor",
                "Down-", "#Gprots", "Ref", "Name", "Phys. /", "Gs", "Gi/o", "Gq/11", "G12/13",
                "Primary", "#Fam", "Gs", "Gi/o", "Gq/11", "G12/13"]

PROVENANCE = {
    "source": "GproteinDb",
    "url": URL,
    "license": "Per-source terms (no data license is stated on the page); each row names its dataset and paper",
}


def _text(cell: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", cell))).strip()


def _refs(cell: str) -> list[dict]:
    """Papers listed in a row's reference pop-over, as the page gives them."""
    out = []
    for content in re.findall(r'data-content="([^"]*)"', cell):
        for href, label in re.findall(r"href='([^']+)'[^>]*>(.*?)</a>", html.unescape(content)):
            ref = {"url": href, "label": _text(label)}
            m = re.search(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", href)
            if m:
                ref["pmid"] = m.group(1)
            m = re.search(r"doi\.org/(.+)$", href)
            if m:
                ref["doi"] = m.group(1)
            out.append(ref)
    return out


def parse(page: str) -> tuple[list[dict], dict]:
    start = page.find('id="familiestabletab"')
    if start < 0:
        raise SystemExit("coupling table not found on the GproteinDb page")
    table = page[start:page.find("</table>", start)]
    head, body = table.split("</thead>", 1)
    labels = [_text(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", head, flags=re.S)]
    labels = [x for x in labels if x]
    # the header check: the labels this stage relies on must appear in order
    pos = 0
    for want in HEADER_ORDER:
        try:
            pos = next(i for i in range(pos, len(labels)) if labels[i].startswith(want)) + 1
        except StopIteration:
            raise SystemExit(f"coupling table header changed: '{want}' not found in order")

    rows, skipped = [], Counter()
    for attrs, inner in re.findall(r"<tr([^>]*)>(.*?)</tr>", body, flags=re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", inner, flags=re.S)
        m = re.search(r'data-source="([^"]*)"', attrs)
        if not m:
            skipped["no data-source"] += 1
            continue
        if len(cells) != EXPECTED_ROW_CELLS:
            raise SystemExit(f"coupling row has {len(cells)} cells, expected {EXPECTED_ROW_CELLS}")
        acc = re.search(r"uniprot/([A-Z0-9]+)", cells[COL["uniprot"]])
        if not acc:
            skipped["no accession"] += 1
            continue
        gto = re.search(r"objectId=(\d+)", cells[COL["gtopdb"]])
        ranks = {}
        for i, fam in enumerate(FAMILIES):
            v = _text(cells[COL["rank0"] + i])
            if v in RANK:
                ranks[fam] = RANK[v]
            elif v == "nc":
                ranks[fam] = 0          # tested, no coupling
            elif v != "-":
                raise SystemExit(f"unknown rank value '{v}' in the coupling table")
        rows.append({
            "dataset": m.group(1),
            "accession": acc.group(1),
            "gtopdbTargetId": gto.group(1) if gto else None,
            "lab": _text(cells[COL["lab"]]),
            "biosensor": _text(cells[COL["biosensor"]]),
            "ligand": _text(cells[COL["ligand"]]),
            "ligandKind": _text(cells[COL["phys"]]),
            "parameter": _text(cells[COL["parameter"]]),
            "ranks": ranks,
            "refs": _refs(cells[COL["ref"]]),
        })
    return rows, dict(skipped)


def main() -> None:
    print("=== Helix7 ETL stage 9: G-protein coupling (GproteinDb) ===")
    retrieved = dt.datetime.now(dt.timezone.utc).isoformat()
    page = fetch_text(URL, timeout=300.0)
    if not page:
        raise SystemExit("could not fetch the GproteinDb coupling page")
    rows, skipped = parse(page)
    by_acc: dict[str, list[dict]] = {}
    for row in rows:
        by_acc.setdefault(row["accession"], []).append(row)

    receptors = read_out("receptors.json")
    n_gto = n_any = n_lab_only = 0
    n_primary = n_secondary = n_evidence = 0
    n_nopaper = 0
    for r in receptors:
        mine = by_acc.get(r.get("uniprot") or "", [])
        coupling, evidence = [], []
        for row in mine:
            if row["dataset"] == "GtoPdb":
                target = row["gtopdbTargetId"]
                for fam in FAMILIES:
                    rank = row["ranks"].get(fam)
                    if rank in (1, 2):
                        coupling.append({
                            "family": fam,
                            "primary": rank == 1,
                            "source": "GtoPdb",
                            "via": "GproteinDb",
                            "sourceId": target,
                            "sourceUrl": (
                                "https://www.guidetopharmacology.org/GRAC/ObjectDisplayForward"
                                f"?objectId={target}" if target else URL),
                            "refs": row["refs"],
                        })
            elif row["dataset"] != "GproteinDb":
                evidence.append({k: row[k] for k in
                                 ("dataset", "lab", "biosensor", "ligand", "ligandKind",
                                  "parameter", "ranks", "refs")})
        r["gProteinCoupling"] = coupling
        r["couplingEvidence"] = evidence
        r["provenance"] = [p for p in r["provenance"] if p.get("source") != "Helix7 curation"]
        if coupling or evidence:
            n_any += 1
            if not any(p.get("source") == "GproteinDb" for p in r["provenance"]):
                r["provenance"].append({**PROVENANCE, "retrievedAt": retrieved})
        if coupling:
            n_gto += 1
            n_primary += sum(1 for c in coupling if c["primary"])
            n_secondary += sum(1 for c in coupling if not c["primary"])
        elif evidence:
            n_lab_only += 1
        n_evidence += len(evidence)
        n_nopaper += sum(1 for e in evidence if not e["refs"])

    ours = {r.get("uniprot") for r in receptors}
    record_source("GproteinDb", url=URL, retrievedAt=retrieved,
                  version="not stated on the page", pageBytes=len(page.encode("utf-8")))
    record_report("coupling", {
        "source": URL,
        "reference": "GtoPdb assignments link the GtoPdb target page; a laboratory row carries the paper GproteinDb lists for it, and says so when GproteinDb lists none",
        "tableRows": len(rows),
        "tableRowsByDataset": dict(Counter(r["dataset"] for r in rows)),
        "tableRowsSkipped": skipped,
        "tableReceptors": len(by_acc),
        "tableReceptorsNotInHelix7": len(set(by_acc) - ours),
        "receptorsWithGtoPdbAnnotation": n_gto,
        "receptorsWithLaboratoryDataOnly": n_lab_only,
        "receptorsWithAnyCoupling": n_any,
        "gtopdbPrimaryAssignments": n_primary,
        "gtopdbSecondaryAssignments": n_secondary,
        "laboratoryRowsKept": n_evidence,
        "laboratoryRowsWithoutAPaperAtGproteinDb": n_nopaper,
    })
    print(f"GtoPdb annotation for {n_gto} receptors ({n_primary} primary, {n_secondary} secondary "
          f"assignments); laboratory data only for {n_lab_only}; {n_evidence} laboratory rows kept")
    write_out("receptors.json", receptors)


if __name__ == "__main__":
    main()
