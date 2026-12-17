import type { SourceName } from "./types";

/**
 * Single source of truth for data provenance and licensing.
 *
 * Every dataset Helix7 redistributes is registered here with its license, the
 * required attribution, and the primary citation. This drives the /docs/licenses
 * page, per-record attribution in the UI, and satisfies the share-alike terms of
 * the CC BY-SA sources by keeping attribution visible wherever their data appears.
 */

export type LicenseId =
  | "CC BY 4.0"
  | "CC BY-SA 4.0"
  | "CC BY-SA 3.0"
  | "CC0 1.0"
  | "Per-source terms"
  | "Not applicable"
  | "CC BY-NC-SA 4.0"
  | "CC BY-SA 4.0 + ODbL"
  | "Depositor terms"
  | "NLM terms"
  | "No license stated";

export interface LicenseInfo {
  id: LicenseId;
  name: string;
  url: string;
  /** Does the license require derivative works to share alike? */
  shareAlike: boolean;
  /** Does it require attribution? */
  attribution: boolean;
}

export const LICENSES: Record<LicenseId, LicenseInfo> = {
  "CC BY 4.0": {
    id: "CC BY 4.0",
    name: "Creative Commons Attribution 4.0",
    url: "https://creativecommons.org/licenses/by/4.0/",
    shareAlike: false,
    attribution: true,
  },
  "CC BY-SA 4.0": {
    id: "CC BY-SA 4.0",
    name: "Creative Commons Attribution-ShareAlike 4.0",
    url: "https://creativecommons.org/licenses/by-sa/4.0/",
    shareAlike: true,
    attribution: true,
  },
  "CC BY-SA 3.0": {
    id: "CC BY-SA 3.0",
    name: "Creative Commons Attribution-ShareAlike 3.0 Unported",
    url: "https://creativecommons.org/licenses/by-sa/3.0/",
    shareAlike: true,
    attribution: true,
  },
  "Per-source terms": {
    id: "Per-source terms",
    name: "No single license: the terms of each primary source apply",
    url: "https://pharos.nih.gov/about",
    shareAlike: false,
    attribution: true,
  },
  "Not applicable": {
    id: "Not applicable",
    name: "Assigned by Helix7; no third-party data",
    url: "/docs",
    shareAlike: false,
    attribution: false,
  },
  "CC BY-NC-SA 4.0": {
    id: "CC BY-NC-SA 4.0",
    name: "Creative Commons Attribution-NonCommercial-ShareAlike 4.0",
    url: "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    shareAlike: true,
    attribution: true,
  },
  "CC0 1.0": {
    id: "CC0 1.0",
    name: "Creative Commons Zero (public domain dedication)",
    url: "https://creativecommons.org/publicdomain/zero/1.0/",
    shareAlike: false,
    attribution: false,
  },
  "CC BY-SA 4.0 + ODbL": {
    id: "CC BY-SA 4.0 + ODbL",
    name: "Contents: Creative Commons Attribution-ShareAlike 4.0. Database: Open Data Commons Open Database License",
    url: "https://www.guidetopharmacology.org/about.jsp#license",
    shareAlike: true,
    attribution: true,
  },
  "Depositor terms": {
    id: "Depositor terms",
    name: "No single license; each depositor's terms apply",
    url: "https://pubchem.ncbi.nlm.nih.gov/docs/downloads",
    shareAlike: false,
    attribution: true,
  },
  "NLM terms": {
    id: "NLM terms",
    name: "No license stated; NLM terms and conditions",
    url: "https://www.nlm.nih.gov/databases/download/terms_and_conditions.html",
    shareAlike: false,
    attribution: true,
  },
  "No license stated": {
    id: "No license stated",
    name: "No license stated; NCBI asks for attribution",
    url: "https://www.ncbi.nlm.nih.gov/clinvar/docs/maintenance_use/",
    shareAlike: false,
    attribution: true,
  },
};

export interface SourceRecord {
  id: SourceName;
  name: string;
  url: string;
  /** What Helix7 uses from this source. */
  role: string;
  license: LicenseId;
  /** Primary citation to include in the resource paper and on the site. */
  citation: string;
  /** DOI or stable link for the citation, if available. */
  citationUrl?: string;
  /** Further papers to cite for the same source. */
  moreCitations?: { citation: string; citationUrl: string }[];
  /** Credit line or terms the source asks to be shown with its data. */
  credit?: string;
}

export const SOURCES: SourceRecord[] = [
  {
    id: "GPCRdb",
    name: "GPCRdb",
    url: "https://gpcrdb.org",
    role: "Receptor list, classification hierarchy, sequences, experimental structures, orphan designations",
    license: "CC BY 4.0",
    citation:
      "Herrera LPT, et al. GPCRdb in 2025: adding odorant receptors, data mapper, structure similarity search and models of physiological ligand complexes. Nucleic Acids Res. 2025;53(D1):D425–D435.",
    citationUrl: "https://doi.org/10.1093/nar/gkae1065",
    moreCitations: [
      {
        citation:
          "Pándy-Szekeres G, et al. GPCRdb in 2023: state-specific structure models using AlphaFold2 and new ligand resources. Nucleic Acids Res. 2023;51(D1):D395–D402.",
        citationUrl: "https://doi.org/10.1093/nar/gkac1013",
      },
    ],
  },
  {
    id: "UniProt",
    name: "UniProtKB",
    url: "https://www.uniprot.org",
    role: "Protein names, gene synonyms, and the Ensembl, NCBI Gene and HGNC identifiers used to join the other sources",
    license: "CC BY 4.0",
    citation:
      "UniProt Consortium. UniProt: the Universal Protein Knowledgebase in 2025. Nucleic Acids Res. 2025;53(D1):D609–D617.",
    citationUrl: "https://doi.org/10.1093/nar/gkae1010",
  },
  {
    id: "GtoPdb",
    name: "IUPHAR/BPS Guide to PHARMACOLOGY",
    url: "https://www.guidetopharmacology.org",
    role: "Ligands typed by pharmacological action, affinities, and primary references",
    license: "CC BY-SA 4.0 + ODbL",
    citation:
      "Harding SD, et al. The IUPHAR/BPS Guide to PHARMACOLOGY in 2024. Nucleic Acids Res. 2024;52(D1):D1438–D1449.",
    citationUrl: "https://doi.org/10.1093/nar/gkad944",
  },
  {
    id: "HPA",
    name: "Human Protein Atlas",
    url: "https://www.proteinatlas.org",
    role: "Consensus tissue RNA expression (nTPM) and single-cell-type RNA expression, joined by Ensembl gene identifier",
    license: "CC BY 4.0",
    citation:
      "Uhlén M, et al. Tissue-based map of the human proteome. Science. 2015;347(6220):1260419.",
    citationUrl: "https://doi.org/10.1126/science.1260419",
  },
  {
    id: "OpenTargets",
    name: "Open Targets Platform",
    url: "https://platform.opentargets.org",
    role: "Scored target–disease associations and target tractability",
    license: "CC0 1.0",
    citation:
      "Ochoa D, et al. The next-generation Open Targets Platform. Nucleic Acids Res. 2023;51(D1):D1353–D1359.",
    citationUrl: "https://doi.org/10.1093/nar/gkac1046",
  },
  {
    id: "ChEMBL",
    name: "ChEMBL",
    url: "https://www.ebi.ac.uk/chembl/",
    role: "Quantitative ligand bioactivities (Ki/IC50/EC50/Kd), compounds, drug mechanisms and clinical phase, for single-protein human targets",
    license: "CC BY-SA 3.0",
    citation:
      "Zdrazil B, et al. The ChEMBL Database in 2023. Nucleic Acids Res. 2024;52(D1):D1180–D1192.",
    citationUrl: "https://doi.org/10.1093/nar/gkad1004",
  },
  {
    id: "PubChem",
    name: "PubChem BioAssay",
    url: "https://pubchem.ncbi.nlm.nih.gov",
    role: "Bioassay measurements deposited against the human protein accession, excluding assays deposited by ChEMBL or GtoPdb (those are taken from the source directly)",
    license: "Depositor terms",
    citation:
      "Kim S, et al. PubChem 2023 update. Nucleic Acids Res. 2023;51(D1):D1373–D1380.",
    citationUrl: "https://doi.org/10.1093/nar/gkac956",
  },
  {
    id: "PubMed",
    name: "PubMed / NCBI E-utilities",
    url: "https://pubmed.ncbi.nlm.nih.gov",
    role: "Literature counts for the development-interest score and the reference library",
    license: "NLM terms",
    citation: "National Library of Medicine. PubMed. Bethesda (MD): NLM.",
    credit:
      "Courtesy of the U.S. National Library of Medicine. The literature counts and reference records are as PubMed returned them on the day of the build; that date is given for PubMed on the page of each release.",
    citationUrl: "https://pubmed.ncbi.nlm.nih.gov",
  },
  {
    id: "PDB",
    name: "RCSB Protein Data Bank",
    url: "https://www.rcsb.org",
    role: "Experimental 3D structure coordinates rendered in the viewer; cross-check of every structure against the UniProt accession",
    license: "CC0 1.0",
    citation:
      "Berman HM, et al. The Protein Data Bank. Nucleic Acids Res. 2000;28(1):235–242.",
    citationUrl: "https://doi.org/10.1093/nar/28.1.235",
  },
  {
    id: "AlphaFold",
    name: "AlphaFold Protein Structure Database",
    url: "https://alphafold.ebi.ac.uk",
    role: "Predicted structure models used when no experimental structure exists",
    license: "CC BY 4.0",
    citation:
      "Jumper J, et al. Highly accurate protein structure prediction with AlphaFold. Nature. 2021;596:583–589.",
    citationUrl: "https://doi.org/10.1038/s41586-021-03819-2",
  },
  {
    id: "Pharos",
    name: "Pharos / TCRD",
    url: "https://pharos.nih.gov",
    role: "Definition of the Target Development Levels (Tclin, Tchem, Tbio, Tdark). Helix7 assigns the levels from its own data and redistributes no Pharos or TCRD records; Pharos states no single license and asks users to respect the licenses of its primary sources",
    license: "Per-source terms",
    citation:
      "Kelleher KJ, et al. Pharos 2023. Nucleic Acids Res. 2023;51(D1):D1405–D1416.",
    citationUrl: "https://doi.org/10.1093/nar/gkac1033",
  },
  {
    id: "ClinVar",
    name: "ClinVar",
    url: "https://www.ncbi.nlm.nih.gov/clinvar/",
    role: "Variants with clinical classification, review status and conditions (GRCh38, single-gene records)",
    license: "No license stated",
    citation:
      "Landrum MJ, et al. ClinVar: updates to support classifications of both germline and somatic variants. Nucleic Acids Res. 2025;53(D1):D1313–D1321.",
    citationUrl: "https://doi.org/10.1093/nar/gkae1090",
  },
  {
    id: "gnomAD",
    name: "gnomAD",
    url: "https://gnomad.broadinstitute.org",
    role: "Population allele frequencies for the ClinVar variants (gnomAD v4.1, GRCh38)",
    license: "CC0 1.0",
    citation:
      "Chen S, et al. A genomic mutational constraint map using variation in 76,156 human genomes. Nature. 2024;625(7993):92–100.",
    citationUrl: "https://doi.org/10.1038/s41586-023-06045-0",
  },
  {
    id: "GproteinDb",
    name: "GproteinDb",
    url: "https://gproteindb.org/signprot/couplings",
    role: "G-protein coupling: the Guide to PHARMACOLOGY transducer annotation and the laboratory coupling datasets, each row with its dataset and paper",
    license: "Per-source terms",
    citation:
      "Pándy-Szekeres G, et al. GproteinDb in 2024: new G protein-GPCR couplings, AlphaFold2-multimer models and interface interactions. Nucleic Acids Res. 2024;52(D1):D466–D475.",
    citationUrl: "https://doi.org/10.1093/nar/gkad1089",
  },
];

export const SOURCE_BY_ID: Record<string, SourceRecord> = Object.fromEntries(
  SOURCES.map((s) => [s.id, s]),
);

/** Convenience: the license that applies to a given source. */
export function licenseForSource(id: string): LicenseInfo | undefined {
  const src = SOURCE_BY_ID[id];
  return src ? LICENSES[src.license] : undefined;
}

/** Public address of the resource. */
export const HELIX7_URL = "https://helix7.dokhlab.org";

/** How to cite Helix7 itself, once published. */
export const HELIX7_CITATION = {
  text: "Helix7: an integrated atlas of the human GPCRome. Dokholyan Laboratory, University of Virginia. Available at https://helix7.dokhlab.org.",
  note: "Manuscript in preparation — update with the published reference and DOI on release.",
};

/**
 * Helix7's own license: that of the GtoPdb contents (CC BY-SA 4.0). ChEMBL is
 * CC BY-SA 3.0, which permits adaptations under a later version of the license.
 */
export const HELIX7_LICENSE: LicenseId = "CC BY-SA 4.0";
