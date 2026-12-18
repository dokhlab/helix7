# Changelog

All notable changes to Helix7 are recorded here. Dates are ISO‑8601.

## [Unreleased]

### Build commit of release 2026.12.16.2
The manifest of release 2026.12.16.2 records build commit `34a25be`. That
commit is not in this repository: before publication, a folder of cached
source responses (`etl/cache-before-20261216b/`, committed by mistake) was
removed from the unpublished history, which changed the commit ids. The
published commit `895b36b` has the same files as `34a25be` apart from that
folder, which the pipeline never read.

### Sources on every number (December 2026, second pass)
- **G-protein coupling is read from GproteinDb** (`etl/s09_coupling.py`); the
  hand-entered assignments are gone. The Guide to PHARMACOLOGY annotation and
  each laboratory dataset row carry their source record and paper, on the page
  and in `coupling.tsv`.
- **Rules in one module** (`etl/rules.py`), evaluated on the whole assay text:
  values outside 1e-6 to 1e9 nM are withheld (`range_withheld.tsv`); a human
  label that rests on the target assignment while the text names an animal is
  shown as "not stated by the assay"; the receptor's affinity state is stored
  where the assay words it; an isolated value 3 or 6 log units from the other
  documents is flagged. Exceptions found by reading the source record are
  listed with their reason in `etl/curated/`.
- **GPCRdb structures RCSB does not map to the accession are classified**
  (`etl/s11_structures.py`); engineered consensus receptors are listed and not
  counted.
- **The approved badge names its source record.**
- **Every number-bearing block names its source, version and release.**
- **A published release is never rewritten** (`etl/s80_release.py`); the
  manifest records the code commit also for scheduled runs; 3Dmol.js is served
  from the site at a pinned version.

### Data pipeline (revision of December 2026)
Counts for each item are in the release manifest (`manifest.json` in every
release directory) and in `REVISION_REPORT.md`; none is repeated here.

- **One documented merge step** (`etl/s20_merge.py`). GtoPdb, ChEMBL and PubChem
  are read into untouched per-source files and merged once. Compound identity is
  the full InChIKey, then a ChEMBL id named by GtoPdb, then the normalized name
  when no structure conflicts. A receptor page carries one record per compound
  and assay type; the record lists every measurement behind it.
- **Values that are not measurements are withheld and counted**: a value shared
  by many molecules of one assay (an assay constant), a value quoted by a review
  for a receptor of unstated origin, and an assay whose text gives an animal
  tissue or receptor and never names human. Each rule writes its list
  (`shared_value_withheld`, `review_withheld.tsv`, `nonhuman_withheld.tsv`).
- **Cross-database copies of one measurement are collapsed**, so a BindingDB
  record read through both ChEMBL and PubChem counts once.
- **Action labels come only from the source**: GtoPdb action, then ChEMBL drug
  mechanism, then ChEMBL activity `action_type`; otherwise "Not annotated". An
  action is never inferred from the assay type.
- **Every PubMed id is validated** with NCBI E-utilities (`etl/s21_references.py`);
  reference lists carry authors, title, journal and year, ranked by the number
  of records citing the paper. Reviews are flagged.
- **Structures are cross-checked against RCSB** (`etl/s11_structures.py`): every
  GPCRdb structure must resolve; entries RCSB maps to the accession and GPCRdb
  does not list are shown separately and not counted.
- **Identifiers from UniProtKB** (`etl/s01b_uniprot.py`): Ensembl gene, NCBI
  Gene and HGNC ids per accession; ambiguous and absent mappings are counted.
- **GPCRdb generic residue numbers** for every receptor (`etl/s12_numbering.py`).
- **ClinVar variants with gnomAD v4 allele frequencies** (`etl/s13_variants.py`).
- **Release manifest and versioned bulk files** (`etl/s80_release.py`): the
  version or retrieval date of every source, and what each stage kept, dropped
  and withheld. Earlier releases stay in the release directory.
- The approved-drug count of a receptor is the number of approved compounds with
  a GtoPdb-curated interaction or a ChEMBL drug mechanism on it. TDL is assigned
  by the rule in `etl/s05_score.py`; it is not copied from Pharos.
- AlphaFold models are read at database version 6 (version 4 files were retired).
- Fixed: a GraphQL error body returned with HTTP 200 was cached as a result.

### Site
- Pharmacology table: one row per compound and assay type, with action and its
  source, value, number and range of measurements, species, reference, and the
  source record. "Load all" lists every compound; "Approved drugs only" filters.
- Structure viewer opens extracellular side up (membrane normal computed from
  the GPCRdb segment annotation); sequence panel with generic numbers.
- "Phylogeny" is renamed "Classification tree" (it draws the GPCRdb
  classification, not a sequence phylogeny); zoom, pan, fold and unfold.
- Light theme, with a toggle in the header.
- Sources page: GPCRdb 2025, UniProt, ClinVar and gnomAD citations added; the
  AlphaFold DOI corrected; ChEMBL license corrected to CC BY-SA 3.0; the Pharos
  entry states that no Pharos or TCRD record is redistributed.
- American spelling throughout.

### Earlier, unreleased

### Added
- **Phylogeny tree search by gene or name.** Autocomplete over gene symbols,
  previous symbols and receptor names/synonyms ("dopamine receptor", "mu
  opioid", "serotonin 2a", "hypocretin"); every match is listed, several genes
  can be highlighted at once, a family can be highlighted in one click, and the
  selection is kept in the URL (`/tree?genes=ADRB2,DRD2`). Unknown terms say
  they are not a human GPCR, with the non-GPCR notes below where they apply.
- **Tree redesign.** Class names curved along a colored outer ring (no
  clipping), gene callouts fanned out with leader lines, lineage drawn for every
  highlighted receptor, and a center readout of the focused receptor.
- **Structure viewer controls.** Stop/spin (still by default under
  reduced-motion), reset view, rainbow vs. per-chain coloring, ligand toggle.
  Only GPCRdb's curated ligand is drawn, named in the corner label; lipids,
  detergents, glycans, water and crystallization additives stay hidden
  (`src/lib/hetGroups.ts`).

### Changed
- **Database: MongoDB → MariaDB** for the deployment at helix7.dokhlab.org
  (`src/lib/mongo.ts` now opens a mysql2 pool; `etl/schema.sql`; `etl/s90_load.py`
  loads MariaDB). Connection settings come from `DBHOST`/`DBPORT`/`HELIX7_DB*`.
- Fuzzy search moved to `src/lib/fuzzySearch.ts` (pure, shared with the tree
  search) and reads its index from MariaDB; behavior unchanged.
- New "h7" logo (`public/h7-new-logo.png`, favicon `src/app/icon.png`).

- **Fuzzy, typo-tolerant search.** Receptor search now scores every receptor in
  memory (Levenshtein + token/prefix matching with colloquial-name expansion),
  so misspellings ("dopmaine", "seratonin", "hisstamine") and lay terms
  ("adrenaline receptor", "beta blocker", "cannabis") resolve to the right GPCRs.
- **"Not a GPCR" guidance.** Queries for ionotropic namesakes that aren't in the
  GPCRome — 5-HT₃, nicotinic ACh, GABA-A, NMDA/AMPA/kainate, glycine, P2X —
  return an explanation of why they're absent and which GPCR relatives to search
  instead, shown inline in the search box.
- **Name-variant receptor search.** The global search box now matches gene
  symbols and their aliases, the systematic GPCRdb name, and the biological and
  common names curated by UniProt (e.g. "beta-2 adrenergic receptor",
  "serotonin 2A", "mu opioid"). Queries are normalized so Greek letters and
  subscripts ("β₂"), spacing ("beta 2" / "beta2") and condensed forms ("5ht2a")
  all resolve. New ETL stage `etl/s10_synonyms.py`.
- **Pharmacology table search, filters and pagination.** A search box (ligand
  name), an assay-type selector, and a binding-affinity (nM) range filter sit
  above the ligand table; results are paginated at 100 rows per page with
  Previous / Next and a go-to-page control. The full ligand set is now loaded
  (previously capped at 400), so the per-action counts are exact.
- **Resizable Pharmacology table columns** — drag the divider on any column
  header in the receptor Pharmacology tab to widen it, so long ligand names
  (e.g. IUPAC chemical names) can be read without truncation.
- **Primary G-protein coupling** (`etl/s09_coupling.py`) — curated canonical
  transducer (Gs/Gi-Go/Gq-G11/G12-13) for the well-characterized receptor
  families; the Signaling panel now shows real coupling with a GPCRdb link
  instead of a placeholder.
- **HPA single-cell expression layer** (`etl/s02b_hpa_singlecell.py`). A
  cell-resolution complement to tissue RNA: per-cell-type nCPM across ~150 human
  cell types, colored by broad cell class. The receptor Expression tab now has
  a Tissue / Single-cell toggle.
- **Organ-system summary** on the tissue view and an expandable full tissue
  list, so finely-subdivided regions (e.g. brain subregions) are never hidden
  below a top-N cutoff.

- **ChEMBL as a ligand/assay source** (`etl/s07_chembl.py`). Resolves each
  receptor's ChEMBL single‑protein human target from its UniProt accession and
  ingests standardized, pChEMBL‑qualified activities (Ki/IC50/EC50/Kd/AC50),
  capped at 500 molecules per receptor and linked to their PubMed references.
- **PubChem BioAssay as a ligand/assay source** (`etl/s08_pubchem.py`).
  Ingests target‑mapped bioassays and deposited high‑throughput screens,
  including compounds present in no other source.
- **Cross‑source de‑duplication.** Ligands are unified across GtoPdb, ChEMBL and
  PubChem by InChIKey then name; equivalent measurements (same receptor, ligand,
  assay type and potency) are dropped so overlap is not double‑counted.
- **`etl/md_to_docx.mjs`** — regenerates the NAR manuscript `.docx` from the
  markdown source of truth (with embedded figures).
- Provenance de‑duplication in the derive step; per‑record source attribution
  now lists GPCRdb · HPA · GtoPdb · Open Targets · ChEMBL · PubChem.

### Fixed
- Silenced a benign React hydration warning caused by browser extensions
  (e.g. Grammarly) injecting attributes on `<body>` before hydration, via
  `suppressHydrationWarning` on the root `<html>`/`<body>`.
- Browsing by the Odorant classes (O1/O2) no longer returns "No receptors
  match": olfactory receptors are hidden by default, but that exclusion is now
  skipped when the user explicitly selects an olfactory class.
- Renamed class O1 from the misleading "Odorant (fish)" to "Odorant (class I)"
  and O2 to "Odorant (class II)", clarifying in the class descriptions that
  these are human class I ("fish-like", OR51/52/56) and class II ("tetrapod")
  odorant receptors — not fish genes.
- 3D structure viewer now falls back to mmCIF for entries without a legacy
  `.pdb` file (e.g. 7B6W), which previously failed to render.
- Docs → GPCR Biology: the PAM mechanism card now spells out "Positive
  allosteric modulator" instead of abbreviating "mod.".

### Changed
- Data coverage expanded from **4,117 → 128,044 distinct ligands** and
  **7,995 → 174,958 interactions** (GtoPdb 7,995 · ChEMBL 91,365 · PubChem
  75,598). Example: dihydrexidine now resolves under DRD1 (Ki 6.2 nM,
  EC50 7.2 nM).
- Source registry (`src/lib/sources.ts`), docs "Ligands & pharmacology" prose,
  Citation & Licenses page, and the NAR manuscript updated for the new sources
  and counts.

## [0.1.0] — 2026‑07‑24

### Added
- Initial Helix7 release: an integrated atlas of the 805 human GPCRs.
- Next.js + TypeScript frontend with MongoDB data layer.
- Staged Python ETL integrating GPCRdb (classification, sequences, structures,
  orphan flags, generic residue numbering), IUPHAR/BPS Guide to PHARMACOLOGY,
  Human Protein Atlas (tissue expression), Open Targets (disease associations),
  PubMed (literature), PDB and AlphaFold (structures), and Pharos (TDL).
- Transparent 0–100 development‑interest score and Target Development Level.
- Interactive visualizations: radial GPCRome map, phylogenetic dendrogram,
  3D structure viewer, anatomical expression map, mechanism‑annotated potency
  plots, and a GPCR structure‑and‑function primer.
- Scheduled data‑refresh service (cron / systemd / launchd / GitHub Actions)
  recording each run in the `meta` collection.
- Data licensing and per‑record attribution; released under CC BY‑SA 4.0.
