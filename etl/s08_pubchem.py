"""Stage 8 — PubChem BioAssay: measurements that reach PubChem from depositors
other than ChEMBL and the Guide to PHARMACOLOGY.

PubChem's target-mapped bioactivity table for a protein is mostly ChEMBL's own
data deposited back into PubChem. Those rows are already read directly from the
pinned ChEMBL release (stage 7), so they are dropped here by depositor — the
`SourceName` of the assay (AID) — not by guessing from values.

What is kept, in order (counts go to the manifest):

  1. type       Activity Name in Ki, Kd, IC50, EC50, AC50 (shown as EC50), Kb,
                Potency (the last two shown as "Other"), with a numeric value;
  2. exact      Activity Qualifier "=" or absent; ">" and "<" are limits, not
                measurements;
  3. outcome    Activity Outcome Active or Unspecified (a value attached to an
                Inactive or Inconclusive outcome is not a potency);
  4. depositor  the AID was not deposited by ChEMBL or by the Guide to
                PHARMACOLOGY (both are read directly);
  5. measured   the value is not shared across the molecules of the assay
                (same rule as stage 7).

Every record keeps its AID, SID and CID. Nothing about action is inferred.

Output: out/src_pubchem.json (compounds, measurements)

Source: https://pubchem.ncbi.nlm.nih.gov  (NCBI/NLM)
"""

from __future__ import annotations

import datetime as dt
import json
import time
from collections import Counter

import httpx

from rules import text_rules
from common import (
    CACHE_DIR,
    OUT_DIR,
    USER_AGENT,
    fetch_json,
    p_from_nm,
    read_out,
    record_report,
    record_source,
    write_out,
)
from s07_chembl import shared_value_groups

PUG = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

ASSAY_FROM_PC = {
    "Ki": "Ki",
    "IC50": "IC50",
    "EC50": "EC50",
    "Kd": "Kd",
    "AC50": "EC50",
    "Kb": "Other",
    "Potency": "Other",
}
KEPT_QUALIFIERS = {"=", ""}
KEPT_OUTCOMES = {"Active", "Unspecified"}
# Depositors whose data Helix7 reads directly from the source.
DIRECT_SOURCES = {"ChEMBL", "IUPHAR/BPS Guide to PHARMACOLOGY"}

PC_DELAY = 0.25  # PubChem asks for <= 5 requests/second
AID_CACHE = CACHE_DIR / "pubchem-aid-sources.json"


def fetch_concise(accession: str) -> list[dict]:
    """Target-mapped bioactivity rows for a UniProt accession (concise table)."""
    data = fetch_json(
        f"{PUG}/protein/accession/{accession}/concise/JSON", timeout=180, delay=PC_DELAY
    )
    if not data or "Table" not in data:
        return []
    tbl = data["Table"]
    ix = {c: i for i, c in enumerate(tbl["Columns"]["Column"])}
    out = []
    for row in tbl.get("Row", []):
        c = row["Cell"]
        out.append(
            {
                "aid": c[ix["AID"]],
                "sid": c[ix["SID"]],
                "cid": c[ix["CID"]],
                "outcome": c[ix["Activity Outcome"]],
                "name": c[ix["Activity Name"]],
                "qualifier": (c[ix["Activity Qualifier"]] or "").strip(),
                "raw": c[ix["Activity Value [uM]"]],
                "assayName": c[ix["Assay Name"]] or "",
                "pmid": (c[ix["PubMed ID"]] or "").strip() or None,
            }
        )
    return out


def aid_sources(aids: list[str]) -> dict[str, dict]:
    """AID -> {source, sourceId}: who deposited the assay. Cached on disk."""
    known: dict[str, dict] = json.loads(AID_CACHE.read_text()) if AID_CACHE.exists() else {}
    todo = [a for a in aids if a not in known]
    if todo:
        print(f"· fetching depositor for {len(todo)} PubChem assays")
    with httpx.Client(timeout=120, headers={"User-Agent": USER_AGENT}) as client:
        for i in range(0, len(todo), 200):
            chunk = todo[i : i + 200]
            for attempt in range(4):
                try:
                    resp = client.post(
                        f"{PUG}/assay/aid/summary/JSON", data={"aid": ",".join(chunk)}
                    )
                    resp.raise_for_status()
                    for s in resp.json()["AssaySummaries"]["AssaySummary"]:
                        known[str(s["AID"])] = {
                            "source": s.get("SourceName"),
                            "sourceId": s.get("SourceID"),
                        }
                    break
                except Exception as exc:  # noqa: BLE001
                    if attempt == 3:
                        raise SystemExit(f"PubChem assay summary failed: {exc}") from exc
                    time.sleep(3 * (attempt + 1))
            time.sleep(PC_DELAY)
            if (i // 200) % 20 == 0:
                AID_CACHE.write_text(json.dumps(known))
                print(f"  [{min(i + 200, len(todo))}/{len(todo)}]")
    AID_CACHE.write_text(json.dumps(known))
    missing = [a for a in aids if a not in known]
    if missing:
        raise SystemExit(f"no depositor returned for {len(missing)} AIDs, e.g. {missing[:5]}")
    return known


def fetch_props(cids: list[str]) -> dict[str, dict]:
    """CID -> {title, inchikey, smiles} in batches."""
    props: dict[str, dict] = {}
    for i in range(0, len(cids), 100):
        chunk = cids[i : i + 100]
        data = fetch_json(
            f"{PUG}/compound/cid/{','.join(chunk)}/property/Title,InChIKey,CanonicalSMILES/JSON",
            timeout=90,
            delay=PC_DELAY,
        )
        for p in (data or {}).get("PropertyTable", {}).get("Properties", []):
            props[str(p["CID"])] = {
                "title": p.get("Title"),
                "inchikey": p.get("InChIKey"),
                "smiles": p.get("CanonicalSMILES") or p.get("ConnectivitySMILES") or p.get("SMILES"),
            }
    return props


def main() -> None:
    print("=== Helix7 ETL stage 8: PubChem ===")
    receptors = read_out("receptors.json")
    targets = [r for r in receptors if r.get("uniprot")]
    print(f"· querying PubChem for {len(targets)} receptors")

    dropped: Counter = Counter()
    candidates: list[dict] = []
    receptors_with_table = 0
    for i, r in enumerate(targets, 1):
        rows = fetch_concise(r["uniprot"])
        if rows:
            receptors_with_table += 1
        for row in rows:
            if row["name"] not in ASSAY_FROM_PC or row["raw"] in ("", None) or not row["cid"]:
                dropped["not a kept potency type with a value and a CID"] += 1
                continue
            try:
                value_um = float(row["raw"])
            except (TypeError, ValueError):
                dropped["value not numeric"] += 1
                continue
            if value_um <= 0:
                dropped["value not positive"] += 1
                continue
            if row["qualifier"] not in KEPT_QUALIFIERS:
                dropped["limit, not a measurement (qualifier > or <)"] += 1
                continue
            if row["outcome"] not in KEPT_OUTCOMES:
                dropped["outcome Inactive or Inconclusive"] += 1
                continue
            row["receptorId"] = r["_id"]
            row["value"] = round(value_um * 1000.0, 6)  # nM
            row["stype"] = row["name"]
            row["assay"] = row["aid"]
            row["mol"] = row["cid"]
            candidates.append(row)
        if i % 100 == 0 or i == len(targets):
            print(f"  [{i}/{len(targets)}] {len(candidates)} candidate rows")

    sources = aid_sources(sorted({c["aid"] for c in candidates}, key=int))
    by_depositor = Counter(sources[c["aid"]]["source"] for c in candidates)
    kept = []
    for c in candidates:
        if sources[c["aid"]]["source"] in DIRECT_SOURCES:
            dropped[f"deposited by {sources[c['aid']]['source']} (read directly)"] += 1
        else:
            kept.append(c)

    flagged = shared_value_groups(kept)
    measured = []
    shared_rows = []
    for c in kept:
        if (c["assay"], c["stype"], c["value"]) in flagged:
            dropped["value shared across molecules of one assay (assay constant)"] += 1
            shared_rows.append((c["aid"], c.get("sid"), c["cid"], c["stype"], c["value"]))
        else:
            measured.append(c)
    with (OUT_DIR / "pubchem_shared_value_withheld.tsv").open("w") as fh:
        fh.write("aid\tsid\tcid\tassay_type\tvalue_nM\n")
        fh.writelines("\t".join("" if x is None else str(x) for x in r) + "\n" for r in shared_rows)
    print(f"· kept {len(measured)} measurements; dropped:")
    for reason, n in dropped.most_common():
        print(f"    {n:>8}  {reason}")

    cids = sorted({c["cid"] for c in measured}, key=int)
    print(f"· resolving names and InChIKeys for {len(cids)} PubChem compounds")
    props = fetch_props(cids)

    compounds = []
    for cid in cids:
        p = props.get(cid, {})
        compounds.append(
            {
                "key": f"pubchem:{cid}",
                "pubchemCid": cid,
                "name": p.get("title") or f"CID {cid}",
                "hasName": bool(p.get("title")),
                "inchiKey": p.get("inchikey"),
                "smiles": p.get("smiles"),
                "synonyms": [],
                "source": "PubChem",
            }
        )

    seen: Counter = Counter()
    out_rows = []
    for c in measured:
        base = f"pubchem:{c['aid']}:{c['sid']}:{c['stype']}"
        seen[base] += 1
        mid = base if seen[base] == 1 else f"{base}:{seen[base]}"
        p = p_from_nm(c["value"])
        out_rows.append(
            {
                "id": mid,
                "source": "PubChem",
                "receptorId": c["receptorId"],
                "ligandKey": f"pubchem:{c['cid']}",
                "assayType": ASSAY_FROM_PC[c["stype"]],
                "typeRaw": c["stype"],
                "relation": "=",
                "relationStated": c["qualifier"] == "=",
                "valueNm": c["value"],
                "pValue": round(p, 2) if p is not None else None,
                "action": None,
                "actionRaw": None,
                # The table is keyed by the human protein's accession, so the
                # species is the depositor's target assignment.
                "species": "Homo sapiens",
                "speciesStated": False,
                "assayDescription": c["assayName"][:600] or None,
                "textRules": text_rules(c["assayName"]),
                "assayId": f"AID {c['aid']}",
                "aid": c["aid"],
                "sid": c["sid"],
                "depositor": sources[c["aid"]]["source"],
                "depositorAssayId": sources[c["aid"]]["sourceId"],
                "outcome": c["outcome"],
                "pmid": c["pmid"],
                "doi": None,
            }
        )

    record_source(
        "PubChem", version="live PUG REST (no release number)", retrievedAt=RETRIEVED,
        endpoint=f"{PUG}/protein/accession/<UniProt>/concise/JSON",
    )
    record_report(
        "pubchemFilter",
        {
            "receptorsWithTable": receptors_with_table,
            "candidateRows": len(candidates),
            "candidateRowsByDepositor": dict(by_depositor.most_common()),
            "kept": len(measured),
            "dropped": dict(dropped),
            "sharedValueGroups": len(flagged),
        },
    )
    write_out("src_pubchem.json", {"compounds": compounds, "measurements": out_rows})


if __name__ == "__main__":
    main()
