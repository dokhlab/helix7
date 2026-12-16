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
W, H = 180 / 25.4, 124 / 25.4
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, 180)
ax.set_ylim(0, 124)
ax.axis("off")
BLUE, GREEN, ORANGE, GREY, INK = "#0072B2", "#009E73", "#D55E00", "#6b7280", "#111827"
FS = 6.0


def box(x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", lw=0.8,
                                edgecolor=color, facecolor="white"))
    ax.add_patch(FancyBboxPatch((x, y + h - 5.2), w, 5.2, boxstyle="round,pad=0,rounding_size=1.2", lw=0,
                                facecolor=color))
    ax.text(x + w / 2, y + h - 2.7, title, ha="center", va="center", color="white", fontsize=6.6, fontweight="bold")
    for i, line in enumerate(lines):
        ax.text(x + 1.6, y + h - 8.3 - i * 3.4, line, ha="left", va="center", color=INK, fontsize=FS)


def arrow(x0, y0, x1, y1):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=7, lw=0.8, color=GREY,
                                 shrinkA=0, shrinkB=0))


cf, pf, mg = rep["chemblFilter"], rep["pubchemFilter"], rep["merge"]
shared = (sum(v for k, v in cf["dropped"].items() if "shared" in k)
          + sum(v for k, v in pf["dropped"].items() if "shared" in k))

# ---- top: the ligand pipeline, three columns ---------------------------------
ax.text(1, 121.5, "Ligand sources (version read)", fontsize=7.2, fontweight="bold", color=INK)
ax.text(58, 121.5, "Processing", fontsize=7.2, fontweight="bold", color=INK)
ax.text(124, 121.5, "Output", fontsize=7.2, fontweight="bold", color=INK)
rows = [
    ("GtoPdb", [f"{f(src['GtoPdb']['interactions'])} curated interactions", "pinned snapshot of 2026-08-13"]),
    ("ChEMBL " + src["ChEMBL"]["version"].replace("CHEMBL_", ""),
     [f"{f(cf['activitiesOfKeptTypes'])} activities read", f"{f(cf['kept'])} kept"]),
    ("PubChem BioAssay", [f"{f(pf['candidateRows'])} candidate rows", f"{f(pf['kept'])} kept"]),
]
y = 104
for title, lines in rows:
    box(1, y, 47, 13.5, title, lines, BLUE)
    arrow(48, y + 6.7, 58, y + 6.7)
    y -= 17

box(58, 91, 54, 27, "Per-source filters", [
    "single human protein target",
    "exact value; no mutant receptor",
    "no ChEMBL duplicate or validity warning",
    "PubChem: not deposited by ChEMBL or GtoPdb",
    f"assay constants withheld: {f(shared)}",
], ORANGE)
box(58, 58, 54, 27, "Merge", [
    "identity: InChIKey, then name",
    f"{f(mg['compounds'])} compounds",
    "one record per receptor, compound, assay type",
    f"{f(mg['records'])} records",
    "action: only as annotated by the source",
], ORANGE)
box(58, 36, 54, 16.5, "Reference check", [
    f"{f(rep['references']['validPmids'])} PubMed ids resolved at NCBI, "
    f"{f(len(rep['references']['invalidPmids']))} invalid",
    "each value: PMID, DOI, patent or source record",
], ORANGE)
arrow(85, 91, 85, 85)
arrow(85, 58, 85, 52.5)

box(124, 68, 55, 37, "Release " + m["release"]["id"], [
    "manifest: source versions; what each",
    "  stage kept, dropped and withheld",
    f"{f(counts['receptorCount'])} receptors",
    "development-interest score",
    "bulk files with SHA-256 checksums",
    "MariaDB",
], GREEN)
box(124, 36, 55, 20, "Access", ["web interface", "REST API", "versioned downloads"], GREEN)
arrow(112, 71.5, 124, 71.5)
arrow(151.5, 68, 151.5, 56)

# ---- bottom: receptor annotation ---------------------------------------------
ax.text(1, 29.5, "Receptor annotation (version read)", fontsize=7.2, fontweight="bold", color=INK)
ann = [
    ("GPCRdb", [f"{f(rep['gpcrdb']['receptors'])} human receptors", f"{f(rep['gpcrdb']['structures'])} structures",
                "generic numbering"]),
    ("UniProtKB " + src["UniProtKB"]["version"], ["names; Ensembl, NCBI", "Gene, HGNC identifiers"]),
    ("RCSB PDB", ["cross-check of", "every structure"]),
    ("HPA " + str(src["Human Protein Atlas"]["version"]), [f"{counts['tissueCount']} tissues", "by Ensembl gene"]),
    ("Open Targets " + str(src["Open Targets Platform"]["version"]), [f"{f(counts['diseaseCount'])} diseases"]),
    ("ClinVar, gnomAD v4", [f"{f(rep['variants']['variants'])} variants"]),
]
w = (178 - 5 * 2.4) / 6
for i, (title, lines) in enumerate(ann):
    box(1 + i * (w + 2.4), 8, w, 18.5, title, lines, BLUE)
ax.plot([1, 179], [4.5, 4.5], color=GREY, lw=0.8)
for i in range(6):
    cx = 1 + i * (w + 2.4) + w / 2
    ax.plot([cx, cx], [8, 4.5], color=GREY, lw=0.8)
ax.text(90, 1.6, "joined to every receptor record of the release", ha="center", va="center", fontsize=FS, color=INK)
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(out / "fig1a_pipeline.png", dpi=600)
fig.savefig(out / "fig1a_pipeline.pdf")
