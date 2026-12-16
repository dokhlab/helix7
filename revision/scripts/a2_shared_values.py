"""A2 — tabulate values shared identically by several distinct molecules within one ChEMBL assay.

Input : ChEMBL 37 activities for the mapped receptors (export_activities.sql).
Output: tables printed to stdout; group list written to a2_shared_groups.tsv.
"""
import sys, pandas as pd, numpy as np
src, out = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, sep="\t", na_values=["NULL"], keep_default_na=False, low_memory=False)
print("rows", len(df), "assays", df.assay_chembl_id.nunique(), "molecules", df.molecule_chembl_id.nunique())
q = df[(df.standard_relation == "=") & df.pchembl_value.notna()].copy()
print("rows with '=' and pChEMBL", len(q), "assays", q.assay_chembl_id.nunique())
asize = q.groupby(["assay_chembl_id", "standard_type"]).molecule_chembl_id.nunique().rename("assay_mols")
g = (q.groupby(["assay_chembl_id", "standard_type", "standard_value"])
       .agg(n_mols=("molecule_chembl_id", "nunique"), n_rows=("activity_id", "size"),
            doc=("document_chembl_id", "first"), desc=("assay_description", "first"),
            target=("target_chembl_id", "first")).reset_index())
g = g.merge(asize, on=["assay_chembl_id", "standard_type"])
g["frac"] = g.n_mols / g.assay_mols
print("\n(assay, type, value) groups by number of distinct molecules sharing the value")
bins = [(1, 1), (2, 2), (3, 4), (5, 9), (10, 10**9)]
for lo, hi in bins:
    s = g[(g.n_mols >= lo) & (g.n_mols <= hi)]
    print(f"  n_mols {lo}-{hi if hi<10**9 else '+'}: groups {len(s):>7}  assays {s.assay_chembl_id.nunique():>6}  rows {int(s.n_rows.sum()):>7}")
print("\nshared groups (n_mols>=2): how round is the value, and what share of the assay carries it")
sh = g[g.n_mols >= 2].copy()
def sigfig(v):
    s = f"{v:.6g}".replace(".", "").lstrip("0").rstrip("0")
    return max(len(s), 1)
sh["sig"] = sh.standard_value.map(sigfig)
print(pd.crosstab(pd.cut(sh.n_mols, [1, 2, 4, 9, 10**9], labels=["2", "3-4", "5-9", "10+"]), sh.sig.clip(upper=4)))
print(pd.crosstab(pd.cut(sh.n_mols, [1, 2, 4, 9, 10**9], labels=["2", "3-4", "5-9", "10+"]),
                  pd.cut(sh.frac, [0, .1, .25, .5, .999, 1], labels=["<=10%", "10-25%", "25-50%", "50-<100%", "100%"])))
sh.sort_values(["n_mols"], ascending=False).to_csv(out, sep="\t", index=False)
pd.set_option("display.width", 250, "display.max_colwidth", 110)
for lo, hi in [(2, 2), (3, 4), (5, 9), (10, 10**9)]:
    s = sh[(sh.n_mols >= lo) & (sh.n_mols <= hi)]
    print(f"\n--- random sample, n_mols {lo}-{hi if hi<10**9 else '+'} (seed 7) ---")
    print(s.sample(min(12, len(s)), random_state=7)[["assay_chembl_id", "standard_type", "standard_value", "n_mols", "assay_mols", "sig", "desc"]].to_string(index=False))
