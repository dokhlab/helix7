/**
 * Helix7 data model.
 *
 * One document per receptor in `receptors`, with tightly-coupled data embedded
 * (classification, expression, coupling) and high-cardinality data in separate
 * collections (`bioactivities`, `ligands`, `references`).
 *
 * Every record carries `provenance` so the UI can attribute each value to its
 * source database and satisfy the share-alike licenses of GtoPdb / ChEMBL / HPA.
 */

/** GPCRdb top-level class codes. */
export type ClassCode = "A" | "B1" | "B2" | "C" | "D1" | "F" | "T2" | "O1" | "O2" | "V1" | "Other";

/** Fredriksson GRAFS grouping. Olfactory/taste sit outside the classic five. */
export type GrafsGroup =
  | "Rhodopsin"
  | "Secretin"
  | "Adhesion"
  | "Glutamate"
  | "Frizzled"
  | "Taste2"
  | "Olfactory"
  | "Other";

export type SourceName =
  | "GPCRdb"
  | "UniProt"
  | "GtoPdb"
  | "ChEMBL"
  | "PubChem"
  | "HPA"
  | "OpenTargets"
  | "ClinVar"
  | "gnomAD"
  | "PDB"
  | "AlphaFold"
  | "PubMed"
  | "ClinicalTrials"
  | "Pharos"
  | "GproteinDb";

export interface Provenance {
  source: SourceName;
  url?: string;
  license?: string;
  retrievedAt: string; // ISO-8601
}

/* ------------------------------------------------------------------ *
 * Classification
 * ------------------------------------------------------------------ */

export interface Classification {
  /** GPCRdb slug of the top-level class, e.g. "001". */
  classSlug: string;
  /** Human-readable class, e.g. "Class A (Rhodopsin)". */
  class: string;
  classCode: ClassCode;
  grafs: GrafsGroup;
  /** Second level, e.g. "Aminergic receptors". */
  ligandTypeSlug?: string;
  ligandType?: string;
  /** Third level, e.g. "Dopamine receptors". */
  familySlug?: string;
  family?: string;
  /** Full slug of the receptor's own family node, e.g. "001_001_004_002". */
  slug: string;
  /** Ancestry from class down to the receptor's own node. */
  lineage: { slug: string; name: string }[];
}

/* ------------------------------------------------------------------ *
 * Structures
 * ------------------------------------------------------------------ */

export interface StructureLigand {
  name: string;
  type?: string;
  /** GPCRdb annotates the pharmacological role of the bound ligand. */
  function?: string;
  pdbChemId?: string;
  smiles?: string;
}

export interface Structure {
  pdbId: string;
  method?: string;
  resolutionA?: number | null;
  /** Receptor activation state: "Active" | "Inactive" | "Intermediate". */
  state?: string;
  publicationDate?: string;
  publicationUrl?: string;
  preferredChain?: string;
  ligands: StructureLigand[];
  /** Whether RCSB holds the entry and maps it to this accession. */
  rcsbStatus?: string;
  /** For an entry RCSB does not map to the accession: why (see etl/s11_structures.py). */
  rcsbClass?: string;
  rcsbNote?: string;
  /** false: an engineered consensus construct, listed and not counted. */
  nativeReceptor?: boolean;
}

/* ------------------------------------------------------------------ *
 * Signaling
 * ------------------------------------------------------------------ */

/** A paper named by the coupling source for one row. */
export interface CouplingRef {
  url: string;
  label: string;
  pmid?: string;
  doi?: string;
}

/** The Guide to PHARMACOLOGY transducer annotation, as relayed by GproteinDb. */
export interface GProteinCoupling {
  /** "Gs" | "Gi/o" | "Gq/11" | "G12/13" (GproteinDb's names) */
  family: string;
  /** true: primary transducer; false: secondary transducer */
  primary: boolean;
  source: "GtoPdb";
  via: "GproteinDb";
  /** GtoPdb target id */
  sourceId: string | null;
  sourceUrl: string;
  refs: CouplingRef[];
}

/** One laboratory dataset row of the GproteinDb coupling browser. */
export interface CouplingEvidence {
  dataset: string;
  lab: string;
  biosensor: string;
  ligand: string;
  /** "Phys" (physiological) | "Surr" (surrogate) | "-" */
  ligandKind: string;
  parameter: string;
  /** family -> rank in that experiment (1 = strongest); 0 = tested, no coupling */
  ranks: Record<string, number>;
  refs: CouplingRef[];
}

/* ------------------------------------------------------------------ *
 * Expression
 * ------------------------------------------------------------------ */

export interface TissueExpression {
  tissue: string;
  /** Organ system this tissue rolls up into, for the body map. */
  organSystem?: string;
  /** Normalized expression (nTPM from HPA). */
  value: number;
  unit: string;
  source: SourceName;
}

/** HPA single-cell type expression — a complementary, cell-resolution layer. */
export interface SingleCellExpression {
  cellType: string;
  /** Broad grouping for color and interpretation in the UI. */
  cellClass?: string;
  /** Normalized expression (nCPM from HPA single-cell). */
  value: number;
  unit: string;
  source: SourceName;
}

/* ------------------------------------------------------------------ *
 * Disease and variation
 * ------------------------------------------------------------------ */

export interface DiseaseAssociation {
  name: string;
  diseaseId?: string; // EFO / MONDO
  /** Open Targets overall association score, 0-1. */
  score?: number;
  therapeuticAreas?: string[];
  source: SourceName;
}

export type ClinicalSignificance =
  | "Pathogenic"
  | "Likely pathogenic"
  | "Uncertain significance"
  | "Likely benign"
  | "Benign"
  | "Conflicting"
  | "Other";

export interface Mutation {
  /** HGVS protein change where available, e.g. "p.Ala215Thr". */
  proteinChange?: string;
  hgvsC?: string;
  rsId?: string;
  clinvarId?: string;
  significance: ClinicalSignificance;
  /** Condition(s) the variant is reported against. */
  conditions: string[];
  /** gnomAD population allele frequency. */
  alleleFrequency?: number | null;
  reviewStatus?: string;
  source: SourceName;
}

/* ------------------------------------------------------------------ *
 * Development-interest score
 * ------------------------------------------------------------------ */

/** Pharos Target Development Level. */
export type Tdl = "Tclin" | "Tchem" | "Tbio" | "Tdark" | "Unknown";

export interface DevInterest {
  /** Composite 0-100. */
  score: number;
  tdl: Tdl;
  components: {
    /** log-scaled PubMed hits — raw counts let a few famous receptors dominate. */
    literature: number;
    clinicalTrials: number;
    ligands: number;
    structures: number;
    approvedDrugs: number;
  };
  raw: {
    citationCount: number;
    trialCount: number;
    ligandCount: number;
    structureCount: number;
    approvedDrugCount: number;
  };
  computedAt: string;
}

/* ------------------------------------------------------------------ *
 * Receptor — the core document
 * ------------------------------------------------------------------ */

export interface Receptor {
  /** GPCRdb entry name, e.g. "drd2_human". Used as the database id and URL slug. */
  _id: string;
  entryName: string;
  gene: string;
  geneSynonyms: string[];
  uniprot: string;
  /** Biological and common names used by the global search box. */
  searchTerms?: string[];
  /** Normalized, space-joined search words. */
  searchNorm?: string;
  /** Normalized words with spaces removed. */
  searchCondensed?: string;
  /** Display name with HTML subscripts stripped, e.g. "D2 receptor". */
  name: string;
  /** GPCRdb name retaining <sub> markup. */
  nameHtml: string;
  sequence: string;
  seqLength: number;
  classification: Classification;
  /** Olfactory and taste receptors have sparse pharmacology; flag for the UI. */
  isOlfactory: boolean;
  isSensory: boolean;
  /** GPCRdb orphan family — no known endogenous ligand. */
  isOrphan: boolean;
  structures: Structure[];
  structureCount: number;
  hasExperimentalStructure: boolean;
  /** AlphaFold model URL, always present as a fallback for the 3D viewer. */
  alphafoldUrl?: string;
  gProteinCoupling: GProteinCoupling[];
  couplingEvidence?: CouplingEvidence[];
  /** Engineered consensus constructs GPCRdb files under this receptor; listed, not counted. */
  engineeredStructureCount?: number;
  expression: TissueExpression[];
  singleCell?: SingleCellExpression[];
  organSystems: string[];
  diseases: DiseaseAssociation[];
  mutations: Mutation[];
  devInterest?: DevInterest;
  /** Ranked papers cited by this receptor's displayed records (see etl/s21_references.py). */
  keyReferences: KeyReference[];
  /** Number of distinct papers cited by the displayed records (keyReferences is the ranked head). */
  referenceCount?: number;
  /** PDB entries RCSB maps to this UniProt accession that GPCRdb does not list. */
  otherPdbEntries?: OtherPdbEntry[];
  variantSummary?: VariantSummary | null;
  uniprotNames?: string[];
  ensemblIds?: string[];
  numberedResidues?: number;
  provenance: Provenance[];
  updatedAt: string;

  /* Rollups added by enrichment stages. */
  ensemblId?: string;
  ligandCount?: number;
  approvedDrugCount?: number;
  approvedDrugs?: { ligandId: string; name: string; basis: string }[];
  diseaseCount?: number;
  therapeuticAreas?: string[];
  tractability?: { modality?: string; bucket?: string }[];
}

/* ------------------------------------------------------------------ *
 * Ligands and assay data
 * ------------------------------------------------------------------ */

export type LigandAction =
  | "Agonist"
  | "Partial agonist"
  | "Antagonist"
  | "Inverse agonist"
  | "Allosteric modulator"
  | "Positive allosteric modulator"
  | "Negative allosteric modulator"
  | "Not annotated";

export interface Ligand {
  _id: string; // ChEMBL id or GtoPdb id
  name: string;
  smiles?: string;
  inchiKey?: string;
  chemblId?: string;
  gtopdbId?: string;
  /** Highest clinical phase reached, 0-4. */
  maxPhase?: number | null;
  isApprovedDrug: boolean;
  source: SourceName;
}

export type AssayType = "Ki" | "IC50" | "EC50" | "Kd" | "pA2" | "Other";

/** One source measurement behind a displayed record (as written by etl/s20_merge.py). */
export interface Measurement {
  /** Identifier in the source database, e.g. "CHEMBL_ACT:24865285". */
  id: string;
  source: SourceName;
  valueNm: number | null;
  pValue?: number | null;
  pmids: string[];
  doi?: string | null;
  patentId?: string | null;
  docId?: string | null;
  assayId?: string | null;
  species?: string | null;
  speciesStated?: boolean;
  /** An animal named in the assay text when the text never names human. */
  speciesInText?: string | null;
  /** "high-affinity state" | "low-affinity state", only when the assay words it. */
  receptorState?: string | null;
  /** Set when this document lies about 3 or 6 log units from at least two other documents that agree. */
  differsFromOthers?: { log10: number; otherDocuments: number } | null;
  year?: number | null;
  alsoReportedBy?: { source: SourceName; id: string }[] | null;
}

/**
 * One displayed record: a compound at a receptor for one assay type.
 * `valueNm` is the representative value (rule in etl/s20_merge.py);
 * `nMeasurements`, `pMin` and `pMax` describe every measurement behind it.
 */
/** The source record behind a compound's approved flag. */
export interface ApprovalRef {
  source: "GtoPdb" | "ChEMBL";
  /** "approved flag" (GtoPdb) | "max_phase 4" (ChEMBL) */
  basis: string;
  id: string;
  url: string;
}

export interface Bioactivity {
  _id?: string;
  approvalRefs?: ApprovalRef[];
  speciesInText?: string | null;
  receptorState?: string | null;
  /** Every state named by a measurement behind this record. */
  receptorStates?: string[];
  receptorId: string;
  receptorUniprot: string;
  receptorGene?: string;
  ligandId: string;
  ligandName: string;
  action: LigandAction | string;
  /** Which source annotated the action; absent when "Not annotated". */
  actionSource?: string | null;
  actionsAll?: { action: string; source: string }[];
  actionConflict?: boolean;
  assayType: AssayType | string;
  isApprovedDrug?: boolean;
  isEndogenous?: boolean;
  isPrimaryTarget?: boolean;
  selectivity?: string | null;
  /** Normalized to nanomolar. */
  valueNm: number | null;
  /** -log10(M). */
  pValue?: number | null;
  relation?: string;
  nMeasurements?: number;
  nQuantitative?: number;
  nDocuments?: number;
  pMin?: number | null;
  pMax?: number | null;
  /** Species of the receptor in the assay, as the source states it. */
  species?: string | null;
  speciesStated?: boolean;
  assayDescription?: string;
  cellType?: string | null;
  tissue?: string | null;
  source: SourceName;
  sources?: SourceName[];
  /** Identifier of the representative measurement in its source database. */
  sourceRecordId?: string;
  sourceUrl?: string;
  assayId?: string;
  docId?: string;
  referencePmids?: string[];
  referencePmid?: string;
  referenceDoi?: string;
  referencePatent?: string;
  referenceYear?: number | null;
  /** "PubMed" | "DOI" | "patent" | "source record": what backs the value. */
  referenceKind?: string;
  /** PubMed types the cited paper as a review: the value is a secondary report. */
  referenceIsReview?: boolean;
  /** False for records a receptor page shows only after "Load all". */
  inDefaultView?: boolean;
  measurements?: Measurement[];
}

export interface KeyReference {
  pmid: string;
  nRecords: number;
  title?: string;
  firstAuthor?: string | null;
  authorCount?: number;
  journal?: string | null;
  year?: number | null;
  doi?: string | null;
  isReview?: boolean;
}

export interface OtherPdbEntry {
  pdbId: string;
  title?: string;
  method?: string;
  resolutionA?: number | null;
  releaseDate?: string;
}

/** One ClinVar variation record on a receptor gene (etl/s13_variants.py). */
export interface Variant {
  _id: string;
  variationId: string;
  name: string;
  type?: string;
  /** ClinVar's aggregate classification, verbatim. */
  significance: string;
  significanceGroup: string;
  reviewStatus?: string;
  lastEvaluated?: string | null;
  conditions: string[];
  dbsnp?: string | null;
  /** chrom-pos-ref-alt on GRCh38, when ClinVar gives VCF coordinates. */
  vcf?: string | null;
  origin?: string;
  /** gnomAD v4 allele frequency; null when the allele is not in gnomAD. */
  gnomadAf?: number | null;
  /** False/absent when gnomAD was not queried for this gene. */
  gnomadChecked?: boolean;
}

export interface VariantSummary {
  total: number;
  byGroup: Record<string, number>;
  withGnomadFrequency: number;
  gnomadQueried: boolean;
}

export interface Reference {
  _id: string; // PMID
  pmid: string;
  title: string;
  authors: string[];
  journal?: string;
  year?: number;
  doi?: string;
  /** Receptor ids this reference is cited for. */
  receptorIds: string[];
}

/* ------------------------------------------------------------------ *
 * Precomputed aggregates
 * ------------------------------------------------------------------ */

/** A node in the classification/phylogeny tree, precomputed for the viz. */
export interface TreeNode {
  slug: string;
  name: string;
  classCode?: ClassCode;
  grafs?: GrafsGroup;
  /** Present only on leaves. */
  receptorId?: string;
  gene?: string;
  devScore?: number;
  tdl?: string;
  children?: TreeNode[];
}

export interface GlobalStats {
  _id: string;
  receptorCount: number;
  nonOlfactoryCount: number;
  olfactoryCount: number;
  orphanCount: number;
  structureCount: number;
  receptorsWithStructure: number;
  receptorsWithLigands?: number;
  receptorsWithExpression?: number;
  ligandCount: number;
  approvedDrugCount: number;
  bioactivityCount: number;
  quantitativeAssayCount?: number;
  referencedAssayCount?: number;
  tissueCount?: number;
  distinctPdbEntries?: number;
  recordsWithAssignedAction?: number;
  approvedDrugsActingOnAReceptor?: number;
  receptorsWithVariants?: number;
  quantitativeByReferenceKind?: Record<string, number>;
  diseaseCount: number;
  byClass: { classCode: ClassCode; label: string; count: number }[];
  byTdl?: Record<string, number>;
  computedAt: string;
}

export const COLLECTIONS = {
  receptors: "receptors",
  ligands: "ligands",
  bioactivities: "bioactivities",
  references: "references",
  tree: "tree",
  stats: "stats",
} as const;

/* ------------------------------------------------------------------ *
 * Residue annotation (GPCRdb), one row per receptor in table `residues`
 * ------------------------------------------------------------------ */

/** [sequence number, one-letter amino acid, protein segment, generic number or null]. */
export type ResidueRow = [number, string, string, string | null];

export interface ResidueTable {
  /** Name of the generic numbering scheme as recorded by the ETL; null when it was not recorded. */
  scheme: string | null;
  residues: ResidueRow[];
}
