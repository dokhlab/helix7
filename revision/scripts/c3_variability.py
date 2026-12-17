"""C3: how much do independent measurements of the same quantity disagree?

Input : etl/out/measurements.jsonl.gz of the build under test (argv[1]) - every
        measurement kept by the pipeline after cross-database copies of one
        measurement were collapsed (etl/s20_merge.py).
Output: argv[2]/c3_variability.tsv, c3_pairs.tsv.gz, c3_variability.png/.pdf

Unit of analysis: a (receptor, compound, assay type) triple with quantitative
measurements from >= 2 DIFFERENT PAPERS. A paper is a PubMed id, else a DOI;
measurements that share any PubMed id belong to one paper.
Measurements with neither (patents, database deposits) are left out: the same
patent family or deposit can appear under several identifiers, so they cannot
be shown to be independent. Measurements from the same paper are first reduced
to their median p-value, so replicate rows of one paper do not count twice.
A second table repeats the analysis without triples whose papers report the
identical value (spread 0), which are likely one measurement re-reported
(a reference compound quoted from an earlier paper).
Per triple the spread is max - min of the per-document p-values (log10 units).
Reported per assay type: number of triples, median spread, IQR, fraction of
triples whose spread exceeds 1 log10 unit (with a Wilson 95% interval), and the
same for the SD across papers.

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
by = defaultdict(list)
n_meas = n_unpublished = 0
with gzip.open(src, "rt") as fh:
    for line in fh:
        m = json.loads(line)
        if m.get("pValue") is None:
            continue
        ids = frozenset(m.get("pmids") or []) or (frozenset([m["doi"].lower()]) if m.get("doi") else frozenset())
        if not ids:
            n_unpublished += 1
            continue
        by[(m["receptorId"], m["ligandId"], m["assayType"])].append((ids, m["pValue"]))
        n_meas += 1


def papers(rows):
    """Group measurements into papers: two measurements sharing any PubMed id are one paper."""
    groups = []  # [ids, values]
    for ids, p in rows:
        hit = [g for g in groups if g[0] & ids]
        merged_ids, values = set(ids), [p]
        for g in hit:
            merged_ids |= g[0]
            values += g[1]
            groups.remove(g)
        groups.append([merged_ids, values])
    return groups


spread = defaultdict(list)
sds = defaultdict(list)
triples_total = defaultdict(int)
with gzip.open(out / "c3_pairs.tsv.gz", "wt") as fh:
    fh.write("receptor_id\tcompound_id\tassay_type\tn_papers\tp_min\tp_max\tspread\tsd\tpapers\n")
    for (rid, lid, t), rows in by.items():
        triples_total[t] += 1
        docs = papers(rows)
        if len(docs) < 2:
            continue
        v = np.array([float(np.median(g[1])) for g in docs])
        # rounded so that 8.8 - 7.8 is 1 and not 1.0000000000000009 (it would count as "above 1")
        s, sd = round(float(v.max() - v.min()), 6), float(v.std(ddof=1))
        spread[t].append(s)
        sds[t].append(sd)
        fh.write(f"{rid}\t{lid}\t{t}\t{len(v)}\t{v.min():.4f}\t{v.max():.4f}\t{s:.4f}\t{sd:.4f}\t"
                 + ";".join(",".join(sorted(g[0])) for g in docs) + "\n")


def wilson(k, n, z=1.959964):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


types = [t for t in ("Ki", "Kd", "IC50", "EC50") if len(spread.get(t, [])) >= 30]
head = ["assay_type", "triples_with_a_published_value", "triples_with_2plus_papers", "median_spread_log10", "q1", "q3",
        "n_spread_gt_1", "fraction_gt_1", "wilson95_low", "wilson95_high", "median_sd_log10"]


def table(drop_identical):
    rows = []
    for t in types + ["all"]:
        keys = types if t == "all" else [t]
        x = np.array([v for k in keys for v in spread[k]])
        sd = np.array([v for k in keys for v in sds[k]])
        if drop_identical:
            keep = x > 1e-9
            x, sd = x[keep], sd[keep]
        k = int((x > 1).sum())
        lo, hi = wilson(k, len(x))
        q1, med, q3 = np.percentile(x, [25, 50, 75])
        rows.append([t, sum(triples_total[k2] for k2 in keys), len(x), f"{med:.2f}", f"{q1:.2f}", f"{q3:.2f}",
                     k, f"{k / len(x):.4f}", f"{lo:.4f}", f"{hi:.4f}", f"{np.median(sd):.3f}"])
    return "\n".join("\t".join(map(str, r)) for r in [head] + rows)


txt = table(False)
txt2 = table(True)
(out / "c3_variability.tsv").write_text(txt + "\n")
(out / "c3_variability_without_identical.tsv").write_text(txt2 + "\n")
print(f"measurements with a value and a paper: {n_meas}; with a value and no paper (left out): {n_unpublished}")
print("assay types with fewer than 30 triples are not tabulated:",
      {t: len(v) for t, v in spread.items() if t not in types})
print("ALL TRIPLES WITH >= 2 PAPERS\n" + txt)
print("WITHOUT TRIPLES WHOSE PAPERS REPORT THE IDENTICAL VALUE\n" + txt2)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "axes.linewidth": 0.6,
                     "pdf.fonttype": 42, "savefig.facecolor": "white"})
colors = {"Ki": "#0072B2", "Kd": "#00735A", "IC50": "#D55E00", "EC50": "#CC79A7"}
styles = {"Ki": "-", "Kd": (0, (5, 2)), "IC50": (0, (5, 1.5, 1, 1.5)), "EC50": (0, (1.2, 1.2))}
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(180 / 25.4, 3.0), gridspec_kw={"width_ratios": [1.5, 1]})
xmax = float(np.ceil(max(max(spread[t]) for t in types) * 2) / 2)
grid = np.linspace(0, xmax, int(xmax * 100) + 1)
for t in types:
    x = np.sort(np.array(spread[t]))
    k = int((x > 1).sum())
    lo, hi = wilson(k, len(x))
    g = grid[grid <= x[-1]]
    ax1.plot(g, 1 - np.searchsorted(x, g, side="right") / len(x), color=colors[t], lw=1.4, ls=styles[t],
             label=f"{t}: n = {len(x):,}; {k / len(x):.2f} ({lo:.2f}\u2013{hi:.2f})")
ax1.axvline(1, color="0.45", lw=0.6, ls=(0, (3, 2)))
ax1.set_xlim(-0.12, xmax)
ax1.spines["bottom"].set_bounds(0, xmax)
ax1.set_ylim(-0.03, 1)
ax1.spines["left"].set_bounds(0, 1)
ax1.set_xlabel("Spread across papers, max \u2212 min (log10 units)")
ax1.set_ylabel("Fraction of triples\nexceeding the spread")
ax1.legend(frameon=False, loc="upper right", handlelength=2.6, fontsize=6.5,
           title="n; fraction above 1 log10 unit (95% CI)", title_fontsize=6.5)
ax1.text(-0.16, 1.07, "A", transform=ax1.transAxes, fontsize=11, fontweight="bold", color="#111827")
pos = np.arange(len(types))
# Whiskers end exactly at the 5th and 95th percentiles (boxplot's whis=(5, 95)
# would stop at the most extreme data point inside them).
stats = []
for t in types:
    p5, q1, med, q3, p95 = np.percentile(spread[t], [5, 25, 50, 75, 95])
    stats.append({"whislo": p5, "q1": q1, "med": med, "q3": q3, "whishi": p95, "fliers": []})
bp = ax2.bxp(stats, positions=pos, widths=0.55, showfliers=False, patch_artist=True,
             medianprops={"color": "black", "lw": 1})
for patch, t in zip(bp["boxes"], types):
    patch.set(facecolor=colors[t], alpha=0.55, lw=0.6)
ax2.set_xticks(pos, types)
ax2.set_ylabel("Spread (log10 units)")
ax2.set_xlabel("Assay type")
ax2.axhline(1, color="0.45", lw=0.6, ls=(0, (3, 2)))
ax2.set_ylim(-0.12, None)
ax2.text(-0.24, 1.07, "B", transform=ax2.transAxes, fontsize=11, fontweight="bold", color="#111827")
for ax in (ax1, ax2):
    ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(out / "c3_variability.png", dpi=600)
fig.savefig(out / "c3_variability.pdf")
