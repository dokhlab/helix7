"""C1 + C2: sensitivity of the development-interest score to its weights, and
the correlation of its five components.

Input : etl/out/receptors.json of the build under test (path as argv[1]).
Output: JSON on stdout-directory argv[2]: c1_sensitivity.json, c1_movers.tsv,
        c2_component_spearman.tsv.

The score is S = 100 * sum_k w_k c_k with the five stored components c_k in
[0, 1] (etl/s05_score.py). Receptors are ranked by the unrounded S recomputed
here from the stored components (ties share the average rank).

C1a one-at-a-time: each weight is multiplied by 0.5 and by 1.5; the five
     weights are then rescaled to sum to 1. Ten perturbed rankings.
C1b joint: N_DRAWS weight vectors from Dirichlet(alpha = CONC * w0), numpy
     Generator seeded with SEED; the mean of each weight is its published value.
     CONC sets the spread; the per-weight SD is reported, not assumed.
For each perturbed ranking: Spearman rho against the baseline ranking over all
receptors, and the number of the baseline top 50 that stay in the top 50.
Biggest movers: receptors with the largest |rank change| in any one-at-a-time
perturbation, and those with the widest 5th-95th percentile rank interval
across the Dirichlet draws.

C2: Spearman rho between every pair of the five components over all receptors,
     with the two-sided p-value from scipy and a 95% bootstrap interval
     (2,000 resamples of receptors, same seed).

What a broken analysis would read: with weights unperturbed every rho is
exactly 1 and overlap exactly 50 (asserted below as a self-test).
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, spearmanr

SEED = 20270213
N_DRAWS = 10_000
CONC = 50.0
KEYS = ["literature", "ligands", "approvedDrugs", "structures", "disease"]

receptors = json.load(open(sys.argv[1]))
# Optional argv[3]: "non-olfactory" or "olfactory" restricts the analysis to that subset
# (isOlfactory of the build). Ties: scipy rankdata(method="average") for the ranking and
# scipy spearmanr, which also assigns tied values their average rank.
SUBSET = sys.argv[3] if len(sys.argv) > 3 else "all"
assert SUBSET in ("all", "non-olfactory", "olfactory")
if SUBSET != "all":
    receptors = [r for r in receptors if bool(r["isOlfactory"]) == (SUBSET == "olfactory")]
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
w0 = np.array([receptors[0]["devInterest"]["weights"][k] for k in KEYS])
assert abs(w0.sum() - 1) < 1e-12
C = np.array([[r["devInterest"]["components"][k] for k in KEYS] for r in receptors])
genes = [r["gene"] for r in receptors]
n = len(receptors)


def ranks(w):
    return rankdata(-(C @ w), method="average")


base = ranks(w0)
base_top = set(np.argsort(base, kind="stable")[:50])


def compare(w):
    rk = ranks(w)
    top = set(np.argsort(rk, kind="stable")[:50])
    return spearmanr(base, rk).statistic, len(base_top & top), rk


rho, ov, _ = compare(w0)
assert abs(rho - 1) < 1e-12 and ov == 50, "self-test failed"

oat = []
oat_shift = np.zeros(n)
for i, k in enumerate(KEYS):
    for f in (0.5, 1.5):
        w = w0.copy()
        w[i] *= f
        w /= w.sum()
        rho, ov, rk = compare(w)
        shift = rk - base
        oat_shift = np.where(np.abs(shift) > np.abs(oat_shift), shift, oat_shift)
        j = int(np.argmax(np.abs(shift)))
        oat.append({"weight": k, "factor": f, "weights": dict(zip(KEYS, np.round(w, 4).tolist())),
                    "spearman": round(float(rho), 4), "top50Overlap": ov,
                    "largestMover": {"gene": genes[j], "baselineRank": float(base[j]), "rank": float(rk[j])}})

rng = np.random.default_rng(SEED)
W = rng.dirichlet(CONC * w0, size=N_DRAWS)
rhos, ovs = np.empty(N_DRAWS), np.empty(N_DRAWS, dtype=int)
R = np.empty((N_DRAWS, n), dtype=np.float32)
for d in range(N_DRAWS):
    rhos[d], ovs[d], R[d] = compare(W[d])
lo, hi = np.percentile(R, [5, 95], axis=0)
width = hi - lo


def summary(x):
    return {"median": round(float(np.median(x)), 4), "min": round(float(np.min(x)), 4),
            "max": round(float(np.max(x)), 4), "p5": round(float(np.percentile(x, 5)), 4),
            "p95": round(float(np.percentile(x, 95)), 4)}


ties = {k: {"distinctValues": int(len(np.unique(C[:, i]))), "receptorsAtZero": int((C[:, i] == 0).sum())}
        for i, k in enumerate(KEYS)}
result = {
    "subset": SUBSET, "tieHandling": "average rank (scipy rankdata method='average'; scipy spearmanr)",
    "componentTies": ties, "scoreDistinctValues": int(len(np.unique(C @ w0))),
    "receptors": n, "baselineWeights": dict(zip(KEYS, w0.tolist())),
    "oneAtATime": oat,
    "oneAtATimeSummary": {"spearman": summary([o["spearman"] for o in oat]),
                          "top50Overlap": summary([o["top50Overlap"] for o in oat])},
    "dirichlet": {"seed": SEED, "draws": N_DRAWS, "concentration": CONC,
                  "weightSd": dict(zip(KEYS, np.round(W.std(axis=0), 4).tolist())),
                  "weightP5P95": {k: [round(float(a), 4), round(float(b), 4)]
                                  for k, a, b in zip(KEYS, *np.percentile(W, [5, 95], axis=0))},
                  "spearman": summary(rhos), "top50Overlap": summary(ovs),
                  "baselineTop50AlwaysInTop50": int(sum((R[:, i] <= 50).all() for i in base_top))},
}
(out / "c1_sensitivity.json").write_text(json.dumps(result, indent=1))

order = np.argsort(-np.abs(oat_shift), kind="stable")
with open(out / "c1_movers.tsv", "w") as fh:
    fh.write("gene\tbaseline_rank\tlargest_one_at_a_time_shift\tdirichlet_rank_p5\tdirichlet_rank_p95\tdirichlet_interval_width\t"
             + "\t".join(KEYS) + "\n")
    for i in order:
        fh.write(f"{genes[i]}\t{base[i]:.1f}\t{oat_shift[i]:+.1f}\t{lo[i]:.1f}\t{hi[i]:.1f}\t{width[i]:.1f}\t"
                 + "\t".join(f"{v:.4f}" for v in C[i]) + "\n")

boot = np.random.default_rng(SEED)
idx = boot.integers(0, n, size=(2000, n))
with open(out / "c2_component_spearman.tsv", "w") as fh:
    fh.write("component_a\tcomponent_b\tn\tspearman\tci95_low\tci95_high\tp_value\n")
    for a in range(5):
        for b in range(a + 1, 5):
            res = spearmanr(C[:, a], C[:, b])
            bs = [spearmanr(C[s, a], C[s, b]).statistic for s in idx]
            l, h = np.nanpercentile(bs, [2.5, 97.5])
            fh.write(f"{KEYS[a]}\t{KEYS[b]}\t{n}\t{res.statistic:.4f}\t{l:.4f}\t{h:.4f}\t{res.pvalue:.3g}\n")
print(json.dumps({k: result[k] for k in ("subset", "receptors", "tieHandling", "componentTies", "scoreDistinctValues", "oneAtATimeSummary")}, indent=1))
print(json.dumps(result["dirichlet"], indent=1))
print(open(out / "c2_component_spearman.tsv").read())
