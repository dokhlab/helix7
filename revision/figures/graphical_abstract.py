"""Proposed graphical abstract. Every count is read from the release manifest (argv[1]);
the receptor is the capture made by revision/browser/viewer_nolabels.py (argv[2]):
the Helix7 structure viewer's default view of PDB 6CM4, extracellular side up.
Output: argv[3]/graphical_abstract.{png,pdf} (white background, 600 dpi PNG, vector text PDF).
The size (180 x 90 mm) is a proposal; the journal's own specification was not checked.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from PIL import Image

m = json.load(open(sys.argv[1])); img = Image.open(sys.argv[2]).convert("RGB"); out = Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
counts, rel = m["counts"], m["release"]
f = lambda n: f"{n:,}"  # noqa: E731
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "pdf.fonttype": 42, "savefig.facecolor": "white"})
W, H = 180, 90
fig = plt.figure(figsize=(W / 25.4, H / 25.4)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
BLUE, GREEN, GREY, INK = "#0072B2", "#00735A", "#5b6472", "#111827"

ax.text(W / 2, H - 6, "Helix7: every value of the human GPCRome with its source record", ha="center", va="center",
        fontsize=9.5, fontweight="bold", color=INK)

# left: the public sources, in the order the pipeline reads them
SOURCES = ["GPCRdb", "UniProtKB", "RCSB PDB", "Guide to PHARMACOLOGY", "ChEMBL", "PubChem", "GproteinDb",
           "Human Protein Atlas", "Open Targets", "ClinVar and gnomAD", "PubMed"]
missing = [s for s in ("GPCRdb", "ChEMBL", "PubChem", "GproteinDb") if s not in m["sources"]]
assert not missing, missing
ax.text(25, H - 15, "Public sources", ha="center", va="center", fontsize=8, fontweight="bold", color=BLUE)
for i, s in enumerate(SOURCES):
    y = H - 21.5 - i * 5.6
    ax.add_patch(FancyBboxPatch((6, y - 2.1), 38, 4.2, boxstyle="round,pad=0,rounding_size=1", lw=0.7, edgecolor=BLUE, facecolor="white"))
    ax.text(25, y, s, ha="center", va="center", fontsize=6.5, color=INK)

# centre: the receptor, cropped to the ribbon
a = np.asarray(img).astype(int)
frame = 24  # the viewer panel draws a thin border at the edge of the canvas; it is not part of the molecule
ys, xs = np.where(a[frame:-frame, frame:-frame].sum(2) < 740)
pad = 30
crop = img.crop((xs.min() + frame - pad, ys.min() + frame - pad, xs.max() + frame + pad, ys.max() + frame + pad))
cw, ch = crop.size
h_mm = 56.0; w_mm = h_mm * cw / ch
x0, y0 = 90 - w_mm / 2, 13.5
ax.imshow(np.asarray(crop), extent=(x0, x0 + w_mm, y0, y0 + h_mm), aspect="auto", zorder=2)
ax.text(90, y0 + h_mm + 2.6, "extracellular side", ha="center", va="center", fontsize=6.5, color=GREY)
ax.text(90, y0 - 2.6, "intracellular side", ha="center", va="center", fontsize=6.5, color=GREY)
ax.text(90, 5.0, "D2 dopamine receptor (endolysin chimera), PDB 6CM4; colored by residue number", ha="center", va="center",
        fontsize=6.5, color=GREY)

arrow = dict(arrowstyle="-|>", mutation_scale=9, lw=1.1, color=GREY, zorder=3)
ax.add_patch(FancyArrowPatch((46.5, 47), (58.5, 47), **arrow))
ax.add_patch(FancyArrowPatch((121.5, 47), (133.5, 47), **arrow))
ax.text(52.5, 51.3, "one build,\none commit", ha="center", va="center", fontsize=6.5, color=GREY)
ax.text(127.5, 51.3, "one\nrelease", ha="center", va="center", fontsize=6.5, color=GREY)

# right: what the release holds
ax.text(155, H - 15, f"Release {rel['id']}", ha="center", va="center", fontsize=8, fontweight="bold", color=GREEN)
ROWS = [(f(counts["receptorCount"]), "human receptors"), (f(counts["structureCount"]), "experimental structures"),
        (f(counts["ligandCount"]), "compounds"), (f(counts["bioactivityCount"]), "assay records")]
for i, (n, label) in enumerate(ROWS):
    y = H - 24 - i * 9.2
    ax.add_patch(FancyBboxPatch((136, y - 3.6), 38, 7.2, boxstyle="round,pad=0,rounding_size=1", lw=0.7, edgecolor=GREEN, facecolor="white"))
    ax.text(155, y + 1.3, n, ha="center", va="center", fontsize=8, fontweight="bold", color=INK)
    ax.text(155, y - 1.9, label, ha="center", va="center", fontsize=6.5, color=INK)
ax.text(155, 22.5, "each value names its\nsource record and release", ha="center", va="center", fontsize=6.5, color=INK)
ax.text(155, 13.5, "web pages · REST API\nversioned bulk files", ha="center", va="center", fontsize=6.5, color=GREY)

fig.savefig(out / "graphical_abstract.png", dpi=600); fig.savefig(out / "graphical_abstract.pdf")
print({"release": rel["id"], "rows": ROWS, "crop_px": crop.size, "receptor_mm": (round(w_mm, 1), h_mm)})
