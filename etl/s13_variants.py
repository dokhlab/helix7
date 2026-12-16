"""Stage 13 — clinical variants: ClinVar, with gnomAD allele frequencies.

ClinVar  variant_summary.txt.gz (NCBI FTP), GRCh38 rows whose single GeneID is
         the receptor's NCBI Gene id (from UniProt, stage 1b). Multi-gene
         records (large deletions and duplications) are not attributed to a
         receptor. Each variant keeps its VariationID, germline classification,
         review status, conditions and dbSNP id.
gnomAD   v4.1 (dataset gnomad_r4), one GraphQL request per Ensembl gene, joined
         on chromosome-position-ref-alt. The allele frequency is
         (exome AC + genome AC) / (exome AN + genome AN). A ClinVar variant
         absent from gnomAD has no frequency (None) — that is not a frequency
         of zero. A gene whose request failed is listed in the manifest.

Output: out/variants.json and a `variantSummary` on each receptor.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import sys
import time
from collections import Counter, defaultdict

import httpx

from common import CACHE_DIR, USER_AGENT, read_out, record_report, record_source, write_out

CLINVAR_URL = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/variant_summary.txt.gz"
GNOMAD_API = "https://gnomad.broadinstitute.org/api"
GNOMAD_DATASET = "gnomad_r4"
GNOMAD_DELAY = 6.5  # the public API allows about 10 requests a minute
BULK = CACHE_DIR / "bulk"
BULK.mkdir(parents=True, exist_ok=True)
CLINVAR = BULK / "clinvar_variant_summary.txt.gz"
GNOMAD_CACHE = CACHE_DIR / "gnomad"
GNOMAD_CACHE.mkdir(exist_ok=True)
RETRIEVED = dt.datetime.now(dt.timezone.utc).isoformat()

GNOMAD_QUERY = (
    "query($g:String!){ gene(gene_id:$g, reference_genome: GRCh38){ symbol "
    "variants(dataset: %s){ variant_id exome{ac an} genome{ac an} } } }" % GNOMAD_DATASET
)

csv.field_size_limit(sys.maxsize)


def significance_group(text: str) -> str:
    t = (text or "").lower()
    if "conflicting" in t:
        return "Conflicting"
    if "pathogenic" in t:
        return "Pathogenic / likely pathogenic"
    if "uncertain" in t:
        return "Uncertain significance"
    if "benign" in t:
        return "Benign / likely benign"
    return "Other"


def clinvar_file() -> str:
    """Download once; return the file's Last-Modified date as its version."""
    stamp = BULK / "clinvar_variant_summary.version"
    if CLINVAR.exists() and CLINVAR.stat().st_size > 100_000_000 and stamp.exists():
        return stamp.read_text().strip()
    print("· downloading ClinVar variant_summary.txt.gz (~460 MB)")
    with httpx.stream("GET", CLINVAR_URL, timeout=1800, follow_redirects=True,
                      headers={"User-Agent": USER_AGENT}) as resp:
        resp.raise_for_status()
        version = resp.headers.get("last-modified", "unknown")
        with CLINVAR.open("wb") as fh:
            for chunk in resp.iter_bytes(1 << 20):
                fh.write(chunk)
    stamp.write_text(version)
    return version


def gnomad_gene(ensembl_id: str) -> dict[str, float] | None:
    """variant_id -> allele frequency for one gene; None when the request failed."""
    path = GNOMAD_CACHE / f"{ensembl_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(4):
        try:
            resp = httpx.post(
                GNOMAD_API, json={"query": GNOMAD_QUERY, "variables": {"g": ensembl_id}},
                timeout=180, headers={"User-Agent": USER_AGENT},
            )
            if resp.status_code == 429:
                time.sleep(60)
                continue
            resp.raise_for_status()
            data = resp.json()
            gene = (data.get("data") or {}).get("gene")
            if gene is None:
                # gnomAD does not know this gene id: an empty, valid answer
                if data.get("errors") and "not found" not in json.dumps(data["errors"]).lower():
                    raise RuntimeError(json.dumps(data["errors"])[:200])
                freqs: dict[str, float] = {}
            else:
                freqs = {}
                for v in gene["variants"]:
                    ac = (v["exome"] or {}).get("ac", 0) + (v["genome"] or {}).get("ac", 0)
                    an = (v["exome"] or {}).get("an", 0) + (v["genome"] or {}).get("an", 0)
                    if an:
                        freqs[v["variant_id"]] = ac / an
            path.write_text(json.dumps(freqs))
            time.sleep(GNOMAD_DELAY)
            return freqs
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(15 * (attempt + 1))
    print(f"  ! gnomAD request failed for {ensembl_id}: {last}")
    return None


def main() -> None:
    print("=== Helix7 ETL stage 13: ClinVar variants and gnomAD frequencies ===")
    receptors = read_out("receptors.json")
    by_gene_id: dict[str, dict] = {}
    for r in receptors:
        for gid in r.get("ncbiGeneIds") or []:
            by_gene_id[gid] = r

    version = clinvar_file()
    print(f"· ClinVar file last modified {version}")
    per_receptor: dict[str, list[dict]] = defaultdict(list)
    # A gene in a pseudoautosomal region (P2RY8) has one ClinVar row per sex
    # chromosome for the same variation. The first row (X) is kept and the
    # other position is listed under it, so a variation is one record.
    seen: dict[tuple[str, str], dict] = {}
    second_rows = 0
    with gzip.open(CLINVAR, "rt", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        for row in reader:
            if row["Assembly"] != "GRCh38":
                continue
            rec = by_gene_id.get(row["GeneID"])
            if rec is None or ";" in row["GeneSymbol"]:
                continue
            pos, ref, alt = row.get("PositionVCF"), row.get("ReferenceAlleleVCF"), row.get("AlternateAlleleVCF")
            vcf = None
            if pos and pos not in ("-1", "na") and ref not in (None, "na", "") and alt not in (None, "na", ""):
                vcf = f"{row['Chromosome']}-{pos}-{ref}-{alt}"
            earlier = seen.get((rec["_id"], row["VariationID"]))
            if earlier is not None:
                second_rows += 1
                if vcf and vcf != earlier["vcf"]:
                    earlier.setdefault("vcfAlso", []).append(vcf)
                continue
            seen[(rec["_id"], row["VariationID"])] = entry = (
                {
                    "_id": row["VariationID"],
                    "receptorId": rec["_id"],
                    "gene": rec["gene"],
                    "variationId": row["VariationID"],
                    "name": row["Name"],
                    "type": row["Type"],
                    "significance": row["ClinicalSignificance"],
                    "significanceGroup": significance_group(row["ClinicalSignificance"]),
                    "reviewStatus": row["ReviewStatus"],
                    "lastEvaluated": row["LastEvaluated"] if row["LastEvaluated"] != "-" else None,
                    "conditions": [c for c in row["PhenotypeList"].split("|") if c and c != "not provided"][:8],
                    "dbsnp": f"rs{row['RS# (dbSNP)']}" if row["RS# (dbSNP)"] not in ("-1", "") else None,
                    "vcf": vcf,
                    "origin": row["OriginSimple"],
                    "source": "ClinVar",
                }
            )
            per_receptor[rec["_id"]].append(entry)
    print(f"· {sum(len(v) for v in per_receptor.values())} ClinVar variants on {len(per_receptor)} receptors")

    failed: list[str] = []
    todo = [r for r in receptors if r.get("ensemblId") and per_receptor.get(r["_id"])]
    print(f"· gnomAD frequencies for {len(todo)} genes (cached requests are free)")
    for i, r in enumerate(todo, 1):
        freqs = gnomad_gene(r["ensemblId"])
        if freqs is None:
            failed.append(r["gene"])
            r["_gnomad"] = None
            continue
        r["_gnomad"] = len(freqs)
        for v in per_receptor[r["_id"]]:
            v["gnomadAf"] = freqs.get(v["vcf"]) if v["vcf"] else None
            v["gnomadChecked"] = True
        if i % 50 == 0 or i == len(todo):
            print(f"  [{i}/{len(todo)}]")

    variants: list[dict] = []
    for r in receptors:
        rows = per_receptor.get(r["_id"], [])
        groups = Counter(v["significanceGroup"] for v in rows)
        r["variantSummary"] = (
            {
                "total": len(rows),
                "byGroup": dict(groups),
                "withGnomadFrequency": sum(1 for v in rows if v.get("gnomadAf") is not None),
                "gnomadQueried": r.get("_gnomad") is not None,
            }
            if rows else None
        )
        r.pop("_gnomad", None)
        variants.extend(rows)

    record_source("ClinVar", version=f"variant_summary.txt.gz last modified {version}",
                  retrievedAt=RETRIEVED, file=CLINVAR_URL)
    record_source("gnomAD", version="v4.1 (dataset gnomad_r4, GRCh38)", retrievedAt=RETRIEVED,
                  endpoint=GNOMAD_API)
    record_report(
        "variants",
        {
            "receptorsWithNcbiGeneId": len({r["_id"] for r in by_gene_id.values()}),
            "receptorsWithVariants": len(per_receptor),
            "variants": len(variants),
            "secondRowsOfOneVariationMerged": second_rows,
            "bySignificanceGroup": dict(Counter(v["significanceGroup"] for v in variants)),
            "variantsWithGnomadFrequency": sum(1 for v in variants if v.get("gnomadAf") is not None),
            "gnomadGenesQueried": len(todo) - len(failed),
            "gnomadGenesFailed": failed,
        },
    )
    write_out("receptors.json", receptors)
    write_out("variants.json", variants)


if __name__ == "__main__":
    main()
