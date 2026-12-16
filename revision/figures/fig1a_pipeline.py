"""Fig. 1A: the Helix7 build pipeline. Every count is read from the release
manifest given as argv[1]; nothing is typed in. Output: argv[2]/fig1a_pipeline.{png,pdf}
(white background, 600 dpi PNG, vector PDF, 180 mm wide).
"""
import json
from email.utils import parsedate_to_datetime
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
W, H = 180 / 25.4, 122 / 25.4
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, 180)
ax.set_ylim(0, 122)
ax.axis("off")
# Okabe-Ito hues, darkened where white header text needs contrast >= 4.5.
BLUE, GREEN, ORANGE, GREY, INK = "#0072B2", "#00735A", "#A84A00", "#5b6472", "#111827"
FS = 6.5


def day(iso):
    return iso[:10]


def box(x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.2", lw=0.8,
                                edgecolor=color, facecolor="white"))
    ax.add_patch(FancyBboxPatch((x, y + h - 5.2), w, 5.2, boxstyle="round,pad=0,rounding_size=1.2", lw=0,
                                facecolor=color))
    ax.text(x + w / 2, y + h - 2.7, title, ha="center", va="center", color="white", fontsize=6.8, fontweight="bold")
    for i, line in enumerate(lines):
        ax.text(x + 1.6, y + h - 8.4 - i * 3.5, line, ha="left", va="center", color=INK, fontsize=FS)


def height(n):
    return 5.2 + 3.2 + (n - 1) * 3.5 + 2.6


def arrow(x0, y0, x1, y1):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=7, lw=0.8, color=GREY,
                                 shrinkA=0, shrinkB=0))


def line(xs, ys):
    ax.plot(xs, ys, color=GREY, lw=0.8, solid_capstyle="butt")


cf, pf, mg = rep["chemblFilter"], rep["pubchemFilter"], rep["merge"]
shared = (sum(v for k, v in cf["dropped"].items() if "shared" in k)
          + sum(v for k, v in pf["dropped"].items() if "shared" in k))
clinvar_day = parsedate_to_datetime(src["ClinVar"]["version"].split("last modified ")[1]).strftime("%Y-%m-%d")
gnomad = src["gnomAD"]["version"].split(" ")[0]

ax.text(0.5, 118.2, "A", fontsize=11, fontweight="bold", color=INK)
ax.text(7, 118.5, "Ligand sources (version or date read)", fontsize=7.4, fontweight="bold", color=INK)
ax.text(62, 118.5, "Processing", fontsize=7.4, fontweight="bold", color=INK)
ax.text(126, 118.5, "Output", fontsize=7.4, fontweight="bold", color=INK)

# ---- ligand sources -----------------------------------------------------------
h2 = height(2)
box(1, 100, 50, h2, "ChEMBL " + src["ChEMBL"]["version"].replace("CHEMBL_", ""),
    [f"{f(cf['activitiesOfKeptTypes'])} activities read", f"{f(cf['kept'])} kept"], BLUE)
box(1, 81, 50, h2, "PubChem BioAssay, read " + day(src["PubChem"]["retrievedAt"]),
    [f"{f(pf['candidateRows'])} candidate rows", f"{f(pf['kept'])} kept"], BLUE)
box(1, 58, 50, h2, "GtoPdb, snapshot " + day(src["GtoPdb"]["retrievedAt"]),
    [f"{f(src['GtoPdb']['interactions'])} curated interactions", "enter the merge unfiltered"], BLUE)

# ---- processing ---------------------------------------------------------------
hf, hm, hr = height(5), height(5), height(2)
yf = 114.5 - hf
box(62, yf, 56, hf, "Per-source filters", [
    "single human protein target",
    "exact value; no mutant receptor",
    "no ChEMBL duplicate or validity warning",
    "PubChem: not deposited by ChEMBL or GtoPdb",
    f"assay constants withheld: {f(shared)}",
], ORANGE)
ym = yf - 6 - hm
box(62, ym, 56, hm, "Merge", [
    "identity: InChIKey, then name",
    "one record per receptor, compound, assay type",
    "action: only as annotated by the source",
    f"{f(mg['compounds'])} compounds in the release",
    f"{f(mg['records'])} records in the release",
], ORANGE)
yr = ym - 6 - hr
box(62, yr, 56, hr, "Reference check", [
    f"{f(rep['references']['validPmids'])} PubMed ids resolved at NCBI, "
    f"{f(len(rep['references']['invalidPmids']))} invalid",
    "each value: PMID, DOI, patent or source record",
], ORANGE)
arrow(90, yf, 90, ym + hm)
arrow(90, ym, 90, yr + hr)
# ChEMBL and PubChem join and enter the filters; GtoPdb enters the merge.
line([51, 56.5], [100 + h2 / 2, 100 + h2 / 2])
line([51, 56.5], [81 + h2 / 2, 81 + h2 / 2])
line([56.5, 56.5], [81 + h2 / 2, 100 + h2 / 2])
arrow(56.5, 97, 62, 97)
arrow(51, 58 + h2 / 2, 62, 58 + h2 / 2)

# ---- output --------------------------------------------------------------------
hrel, hacc = height(5), height(3)
yrel = yr + hr / 2 - hrel / 2 + 4
box(126, yrel, 53, hrel, "Release " + m["release"]["id"], [
    "manifest: source versions; what each",
    "  stage kept, dropped and withheld",
    f"{f(counts['receptorCount'])} receptors; development-interest score",
    "bulk files with SHA-256 checksums",
    "MariaDB",
], GREEN)
yacc = yrel + hrel + 8
box(126, yacc, 53, hacc, "Access", ["web interface", "REST API", "versioned downloads"], GREEN)
arrow(118, yr + hr / 2, 126, yr + hr / 2)
arrow(152.5, yrel + hrel, 152.5, yacc)

# ---- receptor annotation --------------------------------------------------------
ax.text(1, 27.3, "Receptor annotation (version or date read)", fontsize=7.4, fontweight="bold", color=INK)
ann = [
    ("GPCRdb", ["read " + day(src["GPCRdb"]["retrievedAt"]), f"{f(rep['gpcrdb']['receptors'])} receptors",
                f"{f(rep['gpcrdb']['structures'])} structures"]),
    ("UniProtKB", ["release " + src["UniProtKB"]["version"], "names and gene", "identifiers"]),
    ("RCSB PDB", ["read " + day(src["RCSB PDB"]["retrievedAt"]), "every structure", "cross-checked"]),
    ("HPA", ["version " + str(src["Human Protein Atlas"]["version"]), f"{counts['tissueCount']} tissues"]),
    ("Open Targets", ["release " + str(src["Open Targets Platform"]["version"]), f"{f(counts['diseaseCount'])} diseases"]),
    ("ClinVar, gnomAD", ["ClinVar " + clinvar_day, "gnomAD " + gnomad, f"{f(rep['variants']['variants'])} variants"]),
    ("PubMed", ["read " + day(src["PubMed literature counts"]["retrievedAt"]), "literature counts", "(score input)"]),
]
gap = 2.0
w = (178 - 6 * gap) / 7
ha = height(3)
for i, (title, lines) in enumerate(ann):
    x = 1 + i * (w + gap)
    box(x, 1, w, ha, title, lines, BLUE)
    line([x + w / 2, x + w / 2], [1 + ha, 23.5])
line([1 + w / 2, 1 + 6 * (w + gap) + w / 2], [23.5, 23.5])
line([122, 122], [23.5, yrel + 4])
arrow(122, yrel + 4, 126, yrel + 4)
fig.subplots_adjust(0, 0, 1, 1)
fig.savefig(out / "fig1a_pipeline.png", dpi=600)
fig.savefig(out / "fig1a_pipeline.pdf")
