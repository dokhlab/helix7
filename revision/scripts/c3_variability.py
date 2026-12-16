"""C3: how much do independent measurements of the same quantity disagree?

Input : etl/out/measurements.jsonl.gz of the build under test (argv[1]) - every
        measurement kept by the pipeline after cross-database copies of one
        measurement were collapsed (etl/s20_merge.py).
Output: argv[2]/c3_variability.tsv, c3_pairs.tsv.gz, c3_variability.png/.pdf

Unit of analysis: a (receptor, compound, assay type) triple with quantitative
measurements from >= 2 DIFFERENT documents. A document is a PubMed id, else a
DOI, else a patent id, else the source's document/assay id. Measurements from
the same document are first reduced to their median p-value, so replicate rows
of one paper do not count as independent.
Per triple the spread is max - min of the per-document p-values (log10 units).
Reported per assay type: number of triples, median spread, IQR, fraction of
triples whose spread exceeds 1 log unit (with a Wilson 95% interval), and the
same for the SD across documents.

Assumptions, stated: documents are treated as independent although two papers
may come from one laboratory or re-report one value (a review citing a primary
paper); such re-reports with identical values bias the spread DOWN. Species and
assay format are not matched within a triple, which biases the spread UP.
"""
import gzip
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

src, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
by = defaultdict(lambda: defaultdict(list))
n_meas = 0
with gzip.open(src, "rt") as fh:
    for line in fh:
        m = json.loads(line)
        if m.get("pValue") is None:
            continue
        doc = (",".join(m.get("pmids") or []) or m.get("doi") or m.get("patentId")
               or m.get("docId") or m.get("assayId") or m["id"])
        by[(m["receptorId"], m["ligandId"], m["assayType"])][doc].append(m["pValue"])
        n_meas += 1

spread = defaultdict(list)
sds = defaultdict(list)
triples_total = defaultdict(int)
with gzip.open(out / "c3_pairs.tsv.gz", "wt") as fh:
    fh.write("receptor_id\tcompound_id\tassay_type\tn_documents\tp_min\tp_max\tspread\tsd\n")
    for (rid, lid, t), docs in by.items():
        triples_total[t] += 1
        if len(docs) < 2:
            continue
        v = np.array([float(np.median(x)) for x in docs.values()])
        s, sd = float(v.max() - v.min()), float(v.std(ddof=1))
        spread[t].append(s)
        sds[t].append(sd)
        fh.write(f"{rid}\t{lid}\t{t}\t{len(v)}\t{v.min():.2f}\t{v.max():.2f}\t{s:.2f}\t{sd:.3f}\n")


def wilson(k, n, z=1.959964):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


types = [t for t in ("Ki", "Kd", "IC50", "EC50") if spread.get(t)] + sorted(t for t in spread if t not in ("Ki", "Kd", "IC50", "EC50"))
rows = []
for t in types + ["all"]:
    x = np.array(sum((spread[k] for k in types), []) if t == "all" else spread[t])
    sd = np.array(sum((sds[k] for k in types), []) if t == "all" else sds[t])
    k = int((x > 1).sum())
    lo, hi = wilson(k, len(x))
    q1, med, q3 = np.percentile(x, [25, 50, 75])
    rows.append([t, sum(triples_total.values()) if t == "all" else triples_total[t], len(x), f"{med:.2f}", f"{q1:.2f}", f"{q3:.2f}",
                 k, f"{k / len(x):.4f}", f"{lo:.4f}", f"{hi:.4f}", f"{np.median(sd):.3f}"])
head = ["assay_type", "triples_with_a_value", "triples_with_2plus_documents", "median_spread_log10", "q1", "q3",
        "n_spread_gt_1", "fraction_gt_1", "wilson95_low", "wilson95_high", "median_sd_log10"]
txt = "\n".join("\t".join(map(str, r)) for r in [head] + rows)
(out / "c3_variability.tsv").write_text(txt + "\n")
print(f"measurements with a value: {n_meas}")
print(txt)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "axes.linewidth": 0.6,
                     "pdf.fonttype": 42, "savefig.facecolor": "white"})
colors = {"Ki": "#0072B2", "Kd": "#009E73", "IC50": "#D55E00", "EC50": "#CC79A7"}
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 2.9), gridspec_kw={"width_ratios": [1.5, 1]})
grid = np.linspace(0, 4, 401)
for t in types:
    x = np.sort(np.array(spread[t]))
    ax1.plot(grid, 1 - np.searchsorted(x, grid, side="right") / len(x), color=colors.get(t, "0.3"), lw=1.3,
             label=f"{t} (n = {len(x):,})")
ax1.axvline(1, color="0.45", lw=0.6, ls=(0, (3, 2)))
ax1.set_xlim(0, 4)
ax1.set_ylim(0, 1)
ax1.set_xlabel("Spread across documents, max − min (log$_{10}$ units)")
ax1.set_ylabel("Fraction of triples with a larger spread")
ax1.legend(frameon=False, loc="upper right", handlelength=1.4)
ax1.text(-0.16, 1.03, "A", transform=ax1.transAxes, fontsize=11, fontweight="bold")
pos = np.arange(len(types))
bp = ax2.boxplot([spread[t] for t in types], positions=pos, widths=0.55, whis=(5, 95), showfliers=False,
                 patch_artist=True, medianprops={"color": "black", "lw": 1})
for patch, t in zip(bp["boxes"], types):
    patch.set(facecolor=colors.get(t, "0.6"), alpha=0.55, lw=0.6)
ax2.set_xticks(pos, types)
ax2.set_ylabel("Spread (log$_{10}$ units)")
ax2.set_xlabel("Assay type")
ax2.axhline(1, color="0.45", lw=0.6, ls=(0, (3, 2)))
ax2.set_ylim(0, None)
ax2.text(-0.24, 1.03, "B", transform=ax2.transAxes, fontsize=11, fontweight="bold")
for ax in (ax1, ax2):
    ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(out / "c3_variability.png", dpi=600)
fig.savefig(out / "c3_variability.pdf")
