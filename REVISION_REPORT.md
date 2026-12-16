# Helix7 revision report (NAR-04349-Web-S-2026)

Written 2026-12-16. Branch `revision-2027`, based on `88ba36e`. Nothing is pushed, deployed, or changed in production.

## Provenance that applies to every number below

| What | Value |
|---|---|
| Release | `2026.12.16`, built 2026-12-16T02:46:36Z, manifest `gitCommit` `971c993` |
| Pipeline code | stages s01–s08 ran at `3bb7f75`; s20, s21, s04, s13, s05, s09, s10, s06, s80, s90 ran at `971c993`. The code difference in the early stages between those commits is spelling only (`revision/early-stage-code-diff.txt`). A single uninterrupted build at one commit was **not run**; `./etl.sh run_all.py` would do it (the full build of 2026-12-15 took the time logged in `build/full-build-20261215-1953.log`). |
| Staging database | MariaDB 10.11, database `helix7`, in my scratch container `helix7-rev-db` |
| Staging site | `next build` of the branch in my scratch container `helix7-rev-site` (127.0.0.1:3078), 0 warnings or errors (`site-checks/next-build-final.log`) |
| "Before" | The production export of 2026-08-15 (805 receptors, 127,314 ligands, 173,948 interactions), archived unchanged as release `2026.08.15` |
| Raw outputs | `/home/html/storage/helix7/revision/` (called `R/` below) |
| Manifest | `etl/out/manifest.json`, copied to `R/build/manifest-etl-out.json`; build log `R/build/final2-from-s20.log` |

Scripts are in `revision/scripts/` and `revision/figures/`; browser checks in `revision/browser/`.

What each check would read had the fix failed is stated with the check.

---

## A. Data errors named by the referees

### A1. Duplicate records (benperidol, rotigotine, blonanserin on DRD2)

**Cause.** In the August data each of the three is one compound (`gtopdb:9215`, `gtopdb:941`, `gtopdb:7670`); the duplicates are interaction rows, one from GtoPdb and one from ChEMBL, for the same receptor, compound, and assay type. The old load never merged across sources.

**Merge rule** (`etl/s20_merge.py`).
1. Compound identity: full InChIKey; then a ChEMBL id named by GtoPdb; then normalized name with no structural conflict.
2. Same measurement in two databases is counted once: same PubMed id, or one copy has no publication, and the values agree within 0.05 log.
3. One record per receptor, compound, and assay type. The displayed value is the GtoPdb value when GtoPdb curates the pair; otherwise the lower median of the primary reports. Every underlying measurement stays in `measurements`.

**Counts** (manifest `reports.merge`; `R/a/a_reports.json`, script `a_reports.py`).

| | Value |
|---|---:|
| Source entries before merging: GtoPdb / ChEMBL / PubChem | 4,117 / 163,252 / 52,564 |
| Source measurements before merging | 7,995 / 303,665 / 94,823 |
| Compounds after identity merge | 192,849 (unions: InChIKey 27,397; GtoPdb-named ChEMBL id 28; name 81) |
| Compounds in the release | 192,302 |
| Cross-database copies collapsed | 47,590 (45,391 unpublished copy; 2,199 same PubMed id) |
| Records in the release | 295,542 |
| Compounds by source | ChEMBL 136,029; ChEMBL + PubChem 25,300; PubChem 27,014; GtoPdb 2,163; GtoPdb + ChEMBL 1,548; all three 240; GtoPdb + PubChem 8 |

**Residual duplicate rate.**
- Repeated rows for one receptor, compound, assay type: before, 1,816 triples with 2,026 surplus rows (DRD2: 31); after, 0 and 0. Had the merge failed, the "after" count would be above 0.
- Compounds sharing a full InChIKey after the merge: 0.
- Same receptor and same name on different compound ids: before, 389 groups, 817 of 151,141 pairs (0.541%); after, 191 groups, 396 of 271,990 pairs (0.146%). Lists: `R/a/a1_residual_same_name.tsv`, `a1_residual_same_connectivity.tsv`. These are kept apart because the structures conflict (14,482 receptor–connectivity groups hold several stereo or isotope forms). Whether each of the 191 groups is a true duplicate was **not measured**; reading the 191 groups by hand would measure it.

**The three compounds on the staging site** (browser check, `R/site-checks/check2-final.json`): each appears once per assay type on DRD2. Benperidol Ki 26.9 pM (GtoPdb ligand 9215, PMID 9577836, n = 2); rotigotine Ki 60.3 pM (GtoPdb ligand 941, PMID 12086487); blonanserin Ki 141 pM (GtoPdb ligand 7670). Had the merge failed, each name would return two rows.

### A2. Assay constants stored as measurements

**Cause.** ChEMBL assay CHEMBL5149991 (PMID 34110814) stores the radioligand's Kd, 0.0149 nM, on each of 14 test molecules, pramipexole among them.

**Rule** (`etl/s07_chembl.py`, `etl/s08_pubchem.py`). Within one assay and one activity type, a value shared by at least 5 molecules and at least 25% of the assay's molecules, or by at least 3 molecules and at least 50%, is withheld as an assay constant.

**Justification from the data** (`R/chembl37/a2_tabulation.txt`, script `a2_shared_values.py`, ChEMBL 37, 441,249 exact-value rows). Value sharing is common and mostly benign: 21,138 groups are shared by 2 molecules, and 16,965 of those cover 10% or less of their assay. Sharing by many molecules across a large share of an assay is rare: among groups of 10 or more molecules, 137 of 598 cover half or more of the assay. The thresholds sit where a shared value stops being a coincidence of rounding. The rule is a heuristic; its false-positive and false-negative rates were **not measured**. Reading a random sample of withheld groups against the papers would measure them.

**Affected.** ChEMBL: 17,871 values in 350 groups across 303 assays. PubChem: 7,498 values. Total 25,369, listed in `etl/out/chembl_withheld.tsv`.

**Pramipexole.** Before: 14 DRD2 Kd records at 0.0149 nM. After: none; pramipexole Ki is 60.0 nM (n = 12, pKi 5.20–8.41, representative ChEMBL activity 16581682, PMID 27132867). The staging DRD2 page contains no "0.0149". Had the rule failed, the string would be present.

### A3. Cannabidiol Ki 66 pM on DRD2

**Trace.** ChEMBL activities 29084137 (Ki 0.066 nM, "D2-high (unknown origin)") and 29084138 (Ki 2,800 nM, "D2-low") both come from PMID 39612769 (doi:10.1016/j.bmc.2024.118019), which PubMed types as a review. The assay text states no receptor origin. Per its PubMed abstract, the primary report (Seeman 2016, PMID 27754480, doi:10.1038/tp.2016.195) used rat striatum and gives 11 nM at D2High, so the 0.066 nM figure does not match the primary abstract. The full text of either paper was **not read**; reading both would settle where 0.066 nM came from.

**Fix.** Values quoted from a review with no stated receptor origin are withheld (1,497 values; `R/a/review_withheld.tsv`). Cannabidiol now has no DRD2 record. Species is stored and shown on every record; where the assay does not state it, the page says so (52,344 records). Receptor state (D2High, D2Low) is **not stored as a field**; it remains in the assay description only.

### A4. Lisuride EC50 10 pM with no reference

**Trace.** ChEMBL activity 16879809, from patent US-20040213816-A1; the assay does not state the species. The value is kept, n = 1, and now shows the patent link and "(target assignment)" in the species column. Lisuride Ki is 0.66 nM (n = 5). The patent text was **not read**.

### A5. Action labels

**Rule.** GtoPdb action, else ChEMBL drug mechanism, else ChEMBL activity `action_type`, else "Not annotated". Nothing is inferred from assay type or text.

| Unannotated fraction | Before | After |
|---|---:|---:|
| DRD2 records | 441 / 653 (67.5%) | 7,761 / 9,001 (86.2%) |
| DRD2 receptor–compound pairs | 387 / 548 (70.6%) | 7,281 / 8,323 (87.5%) |
| Site-wide records | 95,850 / 173,948 (55.1%) | 256,075 / 295,542 (86.6%) |
| Site-wide pairs | 85,590 / 151,141 (56.6%) | 238,539 / 271,990 (87.7%) |

**The fraction rose.** Two causes: the old labels included actions inferred from the assay type, which are now removed, and the release keeps all records rather than a subset. Action source per pair: GtoPdb 6,812; ChEMBL activity 25,746; ChEMBL mechanism 893. In the default DRD2 view (GtoPdb-curated plus the 500 most potent others) 428 of 616 compounds read "Not annotated". Source: `R/a/a_reports.json`.

### A6. Structure counts

**Cause.** The August data came from an earlier GPCRdb read; the fresh read returns 10 for DRD2. **Rule:** the count is the number of structures GPCRdb curates for the human receptor; RCSB entries mapped to the UniProt accession but absent from GPCRdb are listed separately and not counted.

- DRD2: 10 from GPCRdb, plus 2 further RCSB entries (5AER, 9U5F). This matches the referee's 10 and 12.
- Site total: 2,287 GPCRdb structures on 271 receptors; 584 further RCSB entries on 110 receptors.
- All GPCRdb PDB ids resolve at RCSB (0 not found). 35 are not mapped to the receptor's accession at RCSB (`R/e/structures_not_mapped_or_not_found.tsv`).

### A7. References tab

Record citations are split into PubMed id, DOI, patent, and source record. Metadata for every PubMed id comes from NCBI E-utilities `esummary`. **Ranking rule, per receptor:** number of records citing the paper (descending), then year (descending), then PubMed id (descending). **Limit:** 100 per receptor in the default view; 44 receptors exceed it (maximum 476, DRD2), and "Show all" lists the rest. Reviews are flagged (289 of 8,574 references; 1,967 records cite one).

### A8. Identifier mapping policy

| Identifier | Policy | Counts (810 receptors) |
|---|---|---|
| UniProt | Accession from GPCRdb, checked in UniProtKB 2026_04 | 0 not returned |
| ChEMBL | Linked only when the accession is a component of exactly one SINGLE PROTEIN human target | 370 linked, 0 ambiguous, 440 absent (36 non-olfactory) |
| Ensembl | From UniProt; several genes are all stored, none are chosen | 49 with none, 96 with several |
| NCBI Gene | From UniProt | 26 with none, 4 with several |
| PubChem | Reached through the ChEMBL target or the gene's bioassays; rows deposited by ChEMBL or GtoPdb are dropped | 324,331 ChEMBL-deposited rows dropped |

Absent identifiers carry no data and are listed in the manifest (`reports.uniprotMapping`, `reports.chemblMapping`).

---

## E. Complete audit

Script `revision/scripts/e_audit.py` on `etl/out`; output `R/e/e_audit.json`, `e_audit.md`.

### E1. Data classes

| Data class | Total | Referenced | Unreferenced | Withheld | Basis |
|---|---:|---:|---:|---:|---|
| Receptors | 810 | 810 | 0 | 0 | GPCRdb entry + UniProt accession |
| Classification | 810 | 810 | 0 | 0 | GPCRdb family slug |
| Orphan flag | 88 | 88 | 0 | 0 | GPCRdb "Orphan receptors" node |
| Structures (GPCRdb) | 2,287 | 2,252 | 35 | 0 | PDB id resolves at RCSB and maps to the accession |
| Further RCSB entries | 584 | 584 | 0 | 0 | PDB id; listed, not counted |
| Tissue RNA expression | 37,965 | 37,965 | 0 | 0 | HPA file + Ensembl id |
| Single-cell-type expression | 59,228 | 59,228 | 0 | 0 | HPA file + Ensembl id |
| G-protein coupling | 180 | 0 | 180 | 0 | entered by hand in `etl/s09_coupling.py`; no per-record reference |
| Disease associations | 12,584 | 12,584 | 0 | 0 | Open Targets disease id + Ensembl id |
| Literature counts | 810 | 810 | 0 | 0 | stored PubMed query |
| ClinVar variants | 79,196 | 79,196 | 0 | 0 | VariationID |
| gnomAD frequencies | 58,614 | 58,614 | 0 | 0 | GRCh38 chrom-pos-ref-alt |
| Quantitative records | 293,450 | 293,450 | 0 | 0 | PubMed 178,321; DOI 4,528; patent 40,589; source record only 70,012 |
| Qualitative records | 2,092 | 2,092 | 0 | 0 | PubMed id or source record |
| Assay constants | 25,369 | 0 | 0 | 25,369 | A2 rule |
| Compounds | 192,302 | 192,302 | 0 | 0 | GtoPdb, ChEMBL, or PubChem id |
| Action labels | 39,467 | 39,467 | 0 | 0 | GtoPdb or ChEMBL |
| PubMed references | 8,574 | 8,574 | 0 | 0 | resolved at NCBI |

**Policy result.** Every quantitative record carries a publication, a patent, or a source-record id; 0 were withheld for having neither. 70,012 quantitative records carry a source-record id only (a ChEMBL activity or PubChem AID with no paper). Nothing was back-filled. **The coupling table is the one unreferenced class**: 180 assignments on 169 receptors with no per-record source. It needs references or removal; that is an author decision.

**Further withholding, each counted and listed.**
- Review-quoted values, origin unstated: 1,497 (`R/a/review_withheld.tsv`).
- Assay text gives an animal tissue or receptor and never names human: 308 values in 25 assays (207 animal receptor, 101 animal tissue; `R/a/nonhuman_withheld.tsv`). Of 23 assays read by hand, 22 are correct; CHEMBL5735741 is a false positive (its receptor species is unstated).
- Documents whose values sit 10^3 or 10^6 from at least two agreeing documents, for at least 10 compounds and at least half of the comparable ones: 201 values in 2 sets (PMID 21163647 at the adenosine A3 receptor, Ki, 61 of 67 comparable; patent US-10208071-B2 at FPR2, EC50, 50 of 50; `R/a/unit_withheld.tsv`). The cause in the two documents was **not established**; reading them would.

### E2. PMIDs
8,574 distinct PubMed ids cited; all resolve at NCBI `esummary`; 0 invalid, 0 malformed (manifest `reports.references`). Had validation failed, `invalidPmids` would list ids and they would be removed from the records.

### E3. Sources and versions

| Source | Version or date |
|---|---|
| GPCRdb | read 2026-12-16; the REST API exposes no release number |
| UniProtKB | 2026_04 |
| RCSB PDB | live API, 2026-12-16 |
| Human Protein Atlas | 26.0, `rna_tissue_consensus`; **51 tissues**; 745 receptors with expression; 16 have an Ensembl id and no HPA row |
| Open Targets | 26.09; disease ids are Open Targets (EFO/MONDO) ids; 740 receptors, 2,450 diseases; top 25 stored per receptor; 16 Ensembl ids not returned |
| ChEMBL | 37 (local database, release date 2026-05-01) |
| PubChem | live PUG REST, 2026-12-16; no release number |
| GtoPdb | **pinned snapshot of 2026-08-13** (sha256 `3888155116e1…`); the live download returned a login page. 7,995 interactions, 4,117 ligands |
| ClinVar | `variant_summary.txt.gz`, last modified 2026-12-09 |
| gnomAD | v4.1 (GRCh38); 736 genes queried, 0 failed |
| PubMed literature counts | `"<gene symbol>"[Title/Abstract] OR "<GPCRdb receptor name>"[Title/Abstract]`, run 2026-12-16 |

### E4. Flags
- Classification, family, orphan: GPCRdb.
- Development level (Tclin 162, Tchem 136, Tbio 448, Tdark 64): computed by `etl/s05_score.py` under stated rules in the Pharos convention; not copied from Pharos, and the documentation page now says so.
- Approved flag vs ChEMBL `max_phase` 4 and GtoPdb, over 1,788 compounds present in both: agree approved 354; agree not approved 1,388; GtoPdb only 29; ChEMBL only 17. Disagreement list: `R/e/approved_flag_disagreements.tsv`. 868 compounds are flagged approved; 622 approved drugs act on a receptor.

### E5. Sanity checks
- Values outside 1 fM–1 M: 1 (PTGER4, PubChem AID 1801833, EC50 stored as 0.0; `R/e/values_out_of_range.tsv`). **Left in place; not yet removed.**
- Unit outliers remaining after the document rule: 10 isolated candidates (`R/e/unit_outlier_candidates.tsv`), left in place because one value against two is not enough to withhold.
- Non-human labeled human: 0 records carry a non-human species. 1,595 human-labeled measurements have assay text naming another species and not human; 732 of those name no expression system (`R/e/nonhuman_text_candidates.tsv`). These are candidates, not confirmed errors; they were **not read**.
- Orphaned keys: 0 records with an unknown receptor or compound; 0 compounds with no record; 0 record PMIDs missing from the reference table.
- Receptors with zero records: 502. Of these, 8 have a ChEMBL target with activities (TRHR 302, CCRL2 173, ACKR2 7, and five with 1). For TRHR and CCRL2 every activity is either inexact or has target confidence 8, below the confidence-9 filter (query on `chembl_37`, this session). 13 receptors have RCSB entries and no GPCRdb structure.

### E6. The site's own citations
All 13 cited DOIs resolve at NCBI (`R/e/site_citations.tsv`, script `e_site_citations.py`). One was wrong and is fixed: the AlphaFold DOI read `…03819-9` (0 hits) and is now 10.1038/s41586-021-03819-2 (PMID 34265844). GPCRdb 2025 (doi:10.1093/nar/gkae1065, PMID 39558158) is added. The Pharos/TCRD license text is corrected. The attribution strip now names PubChem BioAssay; PubChem data are loaded (94,823 measurements kept).

---

## C. Analyses

### C1. Score sensitivity
Script `c1_c2_score.py` on `etl/out/receptors.json`; output `R/c/c1_sensitivity.json`, `c1_movers.tsv`. Baseline weights: literature 0.30, ligands 0.20, approved drugs 0.20, structures 0.15, disease 0.15; n = 810.

| Perturbation | Spearman vs baseline | Top-50 overlap |
|---|---|---|
| One weight ±50%, renormalized (10 cases) | median 0.9994, range 0.9933–0.9998 | median 47.5, minimum 44 |
| 10,000 Dirichlet draws, seed 20270213, concentration 50 | median 0.998, range 0.9747–1.000, 5th percentile 0.9894 | median 47, minimum 38, 5th percentile 43 |

26 of the baseline top 50 are in the top 50 in every draw. The largest movers are olfactory receptors whose only nonzero component is disease (OR2F1, baseline rank 514, shifts by 132). Assumption: the Dirichlet concentration of 50 sets the weight spread (SD 0.050–0.063); other concentrations were **not run**.

### C2. Component correlations
Spearman, n = 810 (`R/c/c2_component_spearman.tsv`): literature–ligands 0.811; ligands–structures 0.803; literature–structures 0.739 (95% CI 0.707–0.767); literature–disease 0.714; ligands–drugs 0.705; ligands–disease 0.644; structures–disease 0.626; drugs–structures 0.596; literature–drugs 0.585; drugs–disease 0.525. The components are not independent; the score mostly measures how well studied a receptor is.

### C3. Measurement variability
Script `c3_variability.py` on `etl/out/measurements.jsonl.gz`; output `R/c/c3_variability.tsv`, `c3_variability_without_identical.tsv`, `c3_pairs.tsv.gz`. Unit: one receptor, compound, and assay type reported by two or more distinct papers (papers sharing a PubMed id count as one). Spread: largest minus smallest per-paper median −log10(M).

| Assay | Triples with ≥2 papers | Median spread | IQR | Fraction > 1 log (Wilson 95%) |
|---|---:|---:|---|---|
| Ki | 2,921 | 0.30 | 0.03–0.84 | 19.1% (17.7–20.5) |
| Kd | 87 | 0.40 | 0.14–0.83 | 18.4% (11.7–27.8) |
| IC50 | 940 | 0.51 | 0.16–1.09 | 27.1% (24.4–30.1) |
| EC50 | 1,223 | 0.65 | 0.19–1.33 | 34.0% (31.4–36.7) |
| All | 5,171 | 0.41 | 0.07–1.00 | 24.1% (22.9–25.2) |

Without the 651 triples whose papers report the identical value: 4,520 triples, median 0.54, 27.5% above 1 log (Wilson 26.2–28.8). Left out: 136,273 measurements with no paper. Confounds named: species, cell line, and assay format are not matched within a triple; whether two papers come from one laboratory was not measured.

**Figure:** `R/c/c3_variability.png` and `.pdf` (600 dpi, 180 mm, white background); caption in `R/figures/captions.md`. `figure-designer` verdict: see section D.

---

## B. Site and release

- **B1. Build and refresh.** Fresh build done (above). **Table 2 counts:** 810 receptors (403 non-olfactory, 407 olfactory; class A 287, B1 15, B2 33, C 22, F 11, T2 25, V1 5, O1 57, O2 350, unclassified 5); 88 orphans; 192,302 compounds; 295,542 records; 308 receptors with a record; 2,287 structures on 271 receptors; 745 receptors with expression in 51 tissues; 740 with a disease association; 79,196 variants on 758 receptors; 8,574 references. GPCRdb now returns 810 human receptors; the manuscript says 805. **Monthly refresh: not enabled.** Units are in `etl/deploy/` (systemd timer, cron, launchd); no timer is installed on the host. Installing one needs approval.
- **B2. API and downloads.** `/api/v1` (receptors, records, compounds, references, variants, residues, release, releases, `openapi.json`), JSON or TSV, limit ≤ 1,000, 120 requests per minute. Bulk files at `/download`. Smoke test `scripts/api-smoke.mjs` on the final staging build: 205 passed, 0 failed (`R/api-checks/api-smoke-helix7-final.txt`); it compares API totals with database counts, so a broken endpoint reads as a failed line. Not verified: the client-IP header behind Cloudflare, and the response time of unscoped filters.
- **B3. Versioned releases.** `/releases` lists `2026.12.16` and `2026.08.15`, each with a manifest and SHA-256 sums. The Zenodo archive is prepared and **not uploaded** (see "Zenodo" below). A rebuild with the same release id overwrites it in place; releases are not yet immutable.
- **B4. Variants.** ClinVar and gnomAD v4.1 loaded: 79,196 variants, 58,614 with a gnomAD frequency. The tab reads "Disease & variants".
- **B5.** "Load all" on the pharmacology table (DRD2: 792 rows by default, 9,001 after) and an "Approved drugs only" filter (72 on DRD2).
- **B6.** The tree zooms, pans, and collapses by level; it is named "Classification tree". The word "Phylogeny" no longer occurs in `src/` (grep count 0).
- **B7.** Database engine: MariaDB 10.11 (production server reports 10.11.16). Generic residue numbers: GPCRdb, 810 of 810 receptors. 3D viewer: 3Dmol.js, loaded from `https://3Dmol.org/build/3Dmol-min.js`; **the version is not pinned**. Default camera: extracellular side up, computed in `src/lib/membraneOrientation.ts`; confirmed on DRD2 6CM4 (`R/figures/viewer-drd2-6CM4-clean.png`, ligand pocket at the top).

**Browser check** (`revision/browser/check2.py`, `R/site-checks/check2-final.json`): DRD2 tabs read Structure 10, Pharmacology 8,323, References 476; no page errors; light theme.

---

## D. Figures

- **D1. Fig. 1A pipeline schematic.** `R/figures/fig1a_pipeline.png` and `.pdf` (600 dpi, 180 mm). Every count is read from the manifest by `revision/figures/fig1a_pipeline.py`.
- **D2. Screenshots.** Nine light-theme pages at 4,320 px width (610 dpi at 180 mm) in `R/figures/screenshots/` (`revision/browser/shots.py`, scale 3). Not reviewed by `figure-designer`; they are raw captures, not composed figures.
- **D3. Graphical abstract: not done.** The corrected element is ready (`R/figures/viewer-drd2-6CM4-clean.png`, extracellular side up). Composing the abstract needs the current abstract's layout, which I do not have.
- **`figure-designer` verdicts.** Round 1: REVISE on both. Round 2: REVISE on both (Fig. 1A caption only; variability figure whiskers and caption). Round 3: REVISE on both (GtoPdb box wording; the count of identical-value triples; curves drawn on the axis). **Round 4: PASS on both, no blocking items.** Minor items left: the manifest has no count for the ChEMBL validity-warning filter; `c3_pairs.tsv.gz` rounds the spread to two decimals, so counts taken from it differ slightly from the table; the variability figure has no final number yet.

---

## Zenodo

Prepared locally in `/home/html/storage/helix7/zenodo/2026.12.16/`; **nothing was uploaded** to concept DOI 10.5281/zenodo.21632563.

- `helix7-data-2026.12.16.tar`: the release directory (11 files, each matching `SHA256SUMS`; had a file been altered, `sha256sum -c` would print FAILED for it).
- `helix7-source-<commit>.tar.gz`: `git archive` of the commit that adds this report.
- `SHA256SUMS` for the two archives.

Title, authors, description, and version metadata for the Zenodo record were **not written**; they belong to the authors.

---

## Not done or not measured

1. Single uninterrupted build at one commit (see provenance table).
2. D3 graphical abstract; `figure-designer` review of the screenshots.
3. Monthly refresh timer not installed.
4. Coupling table has no per-record references.
5. One out-of-range value (EC50 0.0) still in the release.
6. Full texts not read: the two cannabidiol papers, the lisuride patent, the two unit-shifted documents.
7. False-positive rates of the three heuristic rules (assay constants, non-human source, unit shift) not measured beyond the 23 assays read.
8. 3Dmol.js version not pinned.
9. Releases can be overwritten by a rebuild with the same id.
10. Manuscript text was not edited in this work.

## Decisions for the authors

1. Push the branch, deploy, replace the production database, install the refresh timer: each waits for approval.
2. GtoPdb downloads are login-gated. The build uses the 2026-08-13 snapshot, committed at `etl/pinned/`. Decide whether that file may go to the public repository, and whether to obtain a key.
3. Receptor count is now 810, not 805.
4. The "Not annotated" fraction rose to 86.6%; the response should state why.
5. Keep, cite, or remove the coupling table.
6. Accept or drop the three heuristic withholding rules.
