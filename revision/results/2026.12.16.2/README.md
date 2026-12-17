# Analysis outputs for Helix7 release 2026.12.16.2

Built at pipeline commit 34a25be (release manifest: `manifest.json`). Every file here is written by
`revision/run_analyses.sh <release dir> <etl/out> <August export> <results dir>` or by the script named below;
`SHA256SUMS` covers the folder.

| Folder or file | Script | Content |
|---|---|---|
| `manifest.json` | etl/s80_release.py | release manifest: source versions, counts, per-stage reports (merge, withholding, mapping, coupling) |
| `a/a_reports.json` | revision/scripts/a_reports.py | before/after of the duplicate, assay-constant and action corrections (before = the August 2026 database) |
| `a/g3_residual_same_name.*` | revision/scripts/g3_residual_same_name.py | compounds left apart that share a name at one receptor |
| `a/g1_pubchem_chembl_pairs.tsv` | revision/scripts/g1_pubchem_chembl_pairs.py | PubChem compounds titled with a ChEMBL id, against the ChEMBL compound |
| `a/g4_merge_closure.json` | revision/scripts/g4_merge_closure.py | compound counts of the merge, step by step |
| `c1_c2_all`, `c1_c2_non-olfactory`, `c1_c2_olfactory` | revision/scripts/c1_c2_score.py | score sensitivity and component correlations |
| `c3/` | revision/scripts/c3_variability.py | variability between papers, with and without identical-value triples |
| `e/` | revision/scripts/e_audit.py | reference audit by data class |
| `f8_source_links.stdout.txt` | revision/scripts/f8_source_links.py | records with a source-record id only: link check |
| `hand-read/` | revision/scripts/f5_sample.py, f5b_constant_sample.py, f6_candidate_records.py | samples and censuses read by hand, and the decisions |
| `site/` | revision/scripts/f7_page_numbers.py, revision/browser/camera_check.py, tab_shots.py, shots.py; scripts/api-smoke.mjs | page audit, default-camera check, API smoke test, screenshots (staging site on this release) |
| `figures/` | revision/figures/*.py, revision/scripts/c3_variability.py | Figure 1A, variability figure, proposed graphical abstract, captions |

The hand-read files in `hand-read/` were made on an earlier build of December 16, 2026 (same sources, same day);
the non-human census is confirmed on this release (the 20 assays withheld are the 20 judged correct).
