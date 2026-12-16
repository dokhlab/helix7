"""Stage 4 — Open Targets Platform: disease associations and tractability.

Gives each receptor its ranked disease list (with the evidence datatypes behind
each score) plus a tractability read-out that feeds the development-interest
score in stage 6.

Ensembl gene IDs are recovered from the HPA consensus file downloaded in stage 2,
which avoids a second ID-mapping round trip.

Source: https://platform.opentargets.org  (CC0 1.0)
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from collections import defaultdict

from common import post_json, read_out, record_report, record_source, write_out

API = "https://api.platform.opentargets.org/api/v4/graphql"
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()
BATCH_SIZE = 20
TOP_DISEASES = 25

PROVENANCE = {
    "source": "OpenTargets",
    "url": "https://platform.opentargets.org",
    "license": "CC0 1.0 — Open Targets Platform",
    "retrievedAt": RETRIEVED,
}

QUERY = """
query Targets($ids: [String!]!, $size: Int!) {
  targets(ensemblIds: $ids) {
    id
    approvedSymbol
    tractability { label modality value }
    associatedDiseases(page: { index: 0, size: $size }) {
      count
      rows {
        score
        datatypeScores { id score }
        disease { id name therapeuticAreas { name } }
      }
    }
  }
}
"""


META_QUERY = "{ meta { apiVersion { x y z } dataVersion { year month iteration } } }"


def release() -> str | None:
    data = post_json(API, {"query": META_QUERY}, use_cache=False)
    try:
        v = data["data"]["meta"]["dataVersion"]
        return f"{v['year']}.{v['month']}" + (f".{v['iteration']}" if v.get("iteration") else "")
    except (TypeError, KeyError):
        return None


def main() -> None:
    print("=== Helix7 ETL stage 4: Open Targets ===")
    receptors = read_out("receptors.json")
    version = release()
    print(f"· Open Targets Platform data release {version}")

    # The Ensembl gene id comes from UniProt (stage 1b) / HPA (stage 2).
    ens_for: dict[str, str] = {}
    for r in receptors:
        ens = r.get("ensemblId") or next(iter(r.get("ensemblIds") or []), None)
        if ens:
            ens_for[r["_id"]] = ens
            r["ensemblId"] = ens
    print(f"· Ensembl ids for {len(ens_for)}/{len(receptors)} receptors")

    unique_ids = sorted(set(ens_for.values()))
    results: dict[str, dict] = {}

    for i in range(0, len(unique_ids), BATCH_SIZE):
        batch = unique_ids[i : i + BATCH_SIZE]
        data = post_json(
            API,
            {"query": QUERY, "variables": {"ids": batch, "size": TOP_DISEASES}},
        )
        got = 0
        if data and data.get("data") and data["data"].get("targets"):
            for t in data["data"]["targets"]:
                if t:
                    results[t["id"]] = t
                    got += 1
        done = min(i + BATCH_SIZE, len(unique_ids))
        print(f"  [{done}/{len(unique_ids)}] batch returned {got} targets")

    # Attach to receptor documents.
    with_disease = 0
    for r in receptors:
        ens = ens_for.get(r["_id"])
        target = results.get(ens) if ens else None
        if not target:
            r["diseases"] = []
            r["diseaseCount"] = 0
            continue

        assoc = target.get("associatedDiseases") or {}
        rows = assoc.get("rows") or []
        diseases = []
        for row in rows:
            d = row.get("disease") or {}
            diseases.append(
                {
                    "name": d.get("name"),
                    "diseaseId": d.get("id"),
                    "score": round(row.get("score") or 0, 4),
                    "therapeuticAreas": [
                        ta["name"] for ta in (d.get("therapeuticAreas") or [])
                    ],
                    "evidence": {
                        ds["id"]: round(ds["score"], 3)
                        for ds in (row.get("datatypeScores") or [])
                    },
                    "source": "OpenTargets",
                    "release": version,
                }
            )
        r["diseases"] = diseases
        r["diseaseCount"] = assoc.get("count") or len(diseases)

        tract = [t for t in (target.get("tractability") or []) if t.get("value")]
        r["tractability"] = [
            {"modality": t.get("modality"), "bucket": t.get("label")} for t in tract
        ]
        r["therapeuticAreas"] = sorted(
            {ta for d in diseases for ta in (d.get("therapeuticAreas") or [])}
        )
        if diseases:
            with_disease += 1
            r["provenance"].append(PROVENANCE)

    record_source("Open Targets Platform", version=version, retrievedAt=RETRIEVED, endpoint=API)
    record_report(
        "openTargets",
        {
            "receptorsWithEnsemblId": len(ens_for),
            "targetsReturned": len(results),
            "ensemblIdsNotReturned": sorted(
                f"{r['gene']} ({ens_for[r['_id']]})" for r in receptors
                if r["_id"] in ens_for and ens_for[r["_id"]] not in results
            ),
            "receptorsWithDisease": with_disease,
            "topDiseasesStoredPerReceptor": TOP_DISEASES,
        },
    )
    print(f"\n{with_disease}/{len(receptors)} receptors have disease associations")
    write_out("receptors.json", receptors)


if __name__ == "__main__":
    main()
