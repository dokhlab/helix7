"""Fig. 1A: the Helix7 build pipeline. Every count is read from the release
manifest given as argv[1]; nothing is typed in. Output: argv[2]/fig1a_pipeline.{png,pdf}
(white background, 600 dpi PNG, vector PDF, 180 mm wide).
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

m = json.load(open(sys.argv[1]))
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
src, rep, counts = m["sources"], m["reports"], m["counts"]
f = lambda n: f"{n:,}"  # noqa: E731

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "pdf.fonttype": 42, "savefig.facecolor": "white"})
W, H = 180 / 25.4, 98 / 25.4
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, 180)
ax.set_ylim(0, 98)
ax.axis("off")
BLUE, GREEN, ORANGE, GREY, INK = "#0072B2", "#009E73", "#D55E00", "#6b7280", "#111827"


def box(x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", lw=0.8,
                                edgecolor=color, facecolor="white"))
    ax.add_patch(FancyBboxPatch((x, y + h - 5.2), w, 5.2, boxstyle="round,pad=0,rounding_size=1.2", lw=0,
                                facecolor=color))
    ax.text(x + w / 2, y + h - 2.7, title, ha="center", va="center", color="white", fontsize=7, fontweight="bold")
    for i, line in enumerate(lines):
        ax.text(x + 1.6, y + h - 8.4 - i * 3.5, line, ha="left", va="center", color=INK, fontsize=6.2)


def arrow(x0, y0, x1, y1):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=7, lw=0.8, color=GREY,
                                 shrinkA=0, shrinkB=0))


cf, pf, mg = rep["chemblFilter"], rep["pubchemFilter"], rep["merge"]
ax.text(1, 95.5, "Sources (version read)", fontsize=7.5, fontweight="bold", color=INK)
rows = [
    ("GPCRdb", [f"{f(rep['gpcrdb']['receptors'])} human receptors", f"{f(rep['gpcrdb']['structures'])} structures"]),
    ("UniProtKB " + src["UniProtKB"]["version"], ["names; Ensembl, NCBI Gene", "and HGNC identifiers"]),
    ("GtoPdb", [f"{f(src['GtoPdb']['interactions'])} curated interactions", src["GtoPdb"]["mode"]]),
    ("ChEMBL " + src["ChEMBL"]["version"].replace("CHEMBL_", ""), [f"{f(cf['activitiesOfKeptTypes'])} activities read", f"{f(cf['kept'])} kept"]),
    ("PubChem BioAssay", [f"{f(pf['candidateRows'])} candidate rows", f"{f(pf['kept'])} kept"]),
]
y = 80.5
for title, lines in rows:
    box(1, y, 44, 13.5, title, lines, BLUE)
    arrow(45, y + 6.7, 53, y + 6.7)
    y -= 16.2

box(53, 64.3, 40, 29.7, "Per-source filters", [
    "single human protein target",
    "exact value; no mutant receptor",
    "no ChEMBL duplicate or warning",
    "PubChem: not deposited by",
    "  ChEMBL or GtoPdb",
    f"assay constants withheld: {f(sum(v for k, v in cf['dropped'].items() if 'shared' in k) + sum(v for k, v in pf['dropped'].items() if 'shared' in k))}",
], ORANGE)
box(53, 30.5, 40, 29.7, "Merge (one documented step)", [
    "identity: InChIKey, then name",
    f"{f(mg['compoundsAfterIdentity'])} compounds",
    "one record per receptor,",
    "  compound and assay type",
    f"{f(mg['records'])} records",
    "action: source-annotated only",
], ORANGE)
box(53, 1, 40, 25.4, "Reference check", [
    "every PMID resolved at NCBI",
    f"{f(rep['references']['validPmids'])} valid, {f(len(rep['references']['invalidPmids']))} removed",
    "each value: PMID, DOI, patent",
    "  or source record identifier",
], ORANGE)
arrow(73, 64.3, 73, 60.2)
arrow(73, 30.5, 73, 26.4)

ax.text(101, 95.5, "Receptor annotation", fontsize=7.5, fontweight="bold", color=INK)
ann = [
    ("RCSB PDB", ["cross-check of every structure"]),
    ("Human Protein Atlas " + str(src["Human Protein Atlas"]["version"]), [f"{counts['tissueCount']} tissues, by Ensembl gene"]),
    ("Open Targets " + str(src["Open Targets"]["version"]), [f"{f(counts['diseaseCount'])} diseases"]),
    ("ClinVar, gnomAD v4", [f"{f(rep['variants']['variants'])} variants"]),
    ("PubMed", ["literature counts (stored query)"]),
]
y = 82.5
for title, lines in ann:
    box(101, y, 40, 11.5, title, lines, BLUE)
    y -= 13.4
arrow(93, 45, 148, 45)
arrow(141, 60, 148, 52)
arrow(93, 13, 148, 38)

box(148, 30.5, 31, 36, "Release", [
    f"release {m['release']['id']}",
    "manifest: versions,",
    "  kept, dropped, withheld",
    "development-interest score",
    "bulk files + SHA-256",
    "MariaDB",
], GREEN)
box(148, 1, 31, 23, "Access", ["web interface", "REST API", "versioned downloads"], GREEN)
arrow(163.5, 30.5, 163.5, 24)
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(out / "fig1a_pipeline.png", dpi=600)
fig.savefig(out / "fig1a_pipeline.pdf")
