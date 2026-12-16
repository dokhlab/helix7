/**
 * Field definitions of every resource the API returns.
 *
 * One list drives three things: the JSON object (key = `name`), the TSV row
 * (column = `tsv`, omitted for fields that have no flat form) and the
 * documentation. JSON keys are those of the stored documents (the same keys as
 * in the release file helix7-<release>.json.gz); TSV column names are those of
 * the release TSV files where the release has the column.
 */

export type FieldType = "string" | "integer" | "number" | "boolean" | "string[]" | "object" | "object[]";

type Doc = Record<string, any>;

export interface Field {
  /** JSON key; a dot makes a nested object (classification.classCode). */
  name: string;
  /** TSV column name; absent = not in TSV output. */
  tsv?: string;
  type: FieldType;
  description: string;
  /** Reads the value from the stored document or SQL row. Default: doc[name] by path. */
  get?: (doc: Doc) => unknown;
}

function byPath(doc: Doc, pathName: string): unknown {
  let cur: any = doc;
  for (const key of pathName.split(".")) {
    if (cur == null) return null;
    cur = cur[key];
  }
  return cur ?? null;
}

function coerce(value: unknown, type: FieldType): unknown {
  if (value === undefined || value === null) return null;
  if (type === "boolean") return Boolean(value);
  if ((type === "number" || type === "integer") && typeof value === "string" && value !== "") {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  return value;
}

export function fieldValue(field: Field, doc: Doc): unknown {
  return coerce(field.get ? field.get(doc) : byPath(doc, field.name), field.type);
}

/** The JSON object of a document: exactly the listed fields, absent values as null. */
export function project(fields: Field[], doc: Doc): Doc {
  const out: Doc = {};
  for (const f of fields) {
    const value = fieldValue(f, doc);
    const keys = f.name.split(".");
    let cur = out;
    for (const key of keys.slice(0, -1)) cur = cur[key] ??= {};
    cur[keys[keys.length - 1]] = value;
  }
  return out;
}

/* ------------------------------------------------------------------ */

export const RECEPTOR_SUMMARY: Field[] = [
  { name: "_id", tsv: "receptor_id", type: "string", description: "Receptor id (the GPCRdb entry name, e.g. drd2_human).", get: (d) => d.id },
  { name: "gene", tsv: "gene", type: "string", description: "Gene symbol." },
  { name: "name", tsv: "name", type: "string", description: "Receptor name." },
  { name: "uniprot", tsv: "uniprot", type: "string", description: "UniProt accession." },
  { name: "classification.classCode", tsv: "class", type: "string", description: "GPCR class code.", get: (d) => d.class_code },
  { name: "classification.class", tsv: "class_name", type: "string", description: "GPCR class name.", get: (d) => d.class_name },
  { name: "classification.grafs", tsv: "grafs", type: "string", description: "GRAFS family.", get: (d) => d.grafs },
  { name: "classification.family", tsv: "family", type: "string", description: "Receptor family.", get: (d) => d.family },
  { name: "classification.familySlug", tsv: "family_slug", type: "string", description: "GPCRdb slug of the receptor family.", get: (d) => d.family_slug },
  { name: "isOlfactory", tsv: "is_olfactory", type: "boolean", description: "Olfactory receptor.", get: (d) => d.is_olfactory },
  { name: "isOrphan", tsv: "is_orphan", type: "boolean", description: "Orphan receptor (GPCRdb orphan family).", get: (d) => d.is_orphan },
  { name: "structureCount", tsv: "structures", type: "integer", description: "Experimental structures of the native receptor curated by GPCRdb (engineered consensus constructs are not counted).", get: (d) => d.structure_count },
  { name: "hasExperimentalStructure", tsv: "has_experimental_structure", type: "boolean", description: "At least one experimental structure.", get: (d) => d.has_experimental_structure },
  { name: "ligandCount", tsv: "compounds", type: "integer", description: "Compounds with at least one record on this receptor.", get: (d) => d.ligand_count },
  { name: "approvedDrugCount", tsv: "approved_drugs", type: "integer", description: "Approved drugs counted for this receptor.", get: (d) => d.approved_drug_count },
  { name: "diseaseCount", tsv: "diseases", type: "integer", description: "Disease associations.", get: (d) => d.disease_count },
  { name: "devInterest.score", tsv: "score", type: "number", description: "Development-interest score.", get: (d) => d.dev_score },
  { name: "devInterest.tdl", tsv: "development_level", type: "string", description: "Target development level.", get: (d) => d.dev_tdl },
];

export const COMPOUND: Field[] = [
  { name: "_id", tsv: "compound_id", type: "string", description: "Compound id." },
  { name: "name", tsv: "name", type: "string", description: "Compound name." },
  { name: "inchiKey", tsv: "inchikey", type: "string", description: "InChIKey." },
  { name: "smiles", tsv: "smiles", type: "string", description: "SMILES." },
  { name: "gtopdbIds", tsv: "gtopdb_ligand_ids", type: "string[]", description: "GtoPdb ligand ids merged into this compound." },
  { name: "chemblIds", tsv: "chembl_ids", type: "string[]", description: "ChEMBL molecule ids merged into this compound." },
  { name: "pubchemCids", tsv: "pubchem_cids", type: "string[]", description: "PubChem compound ids merged into this compound." },
  { name: "gtopdbId", type: "string", description: "First GtoPdb ligand id of the compound." },
  { name: "chemblId", type: "string", description: "First ChEMBL molecule id of the compound." },
  { name: "pubchemCid", type: "string", description: "First PubChem compound id of the compound." },
  { name: "sources", tsv: "sources", type: "string[]", description: "Source databases that list the compound." },
  { name: "source", type: "string", description: "Source whose entry gives the compound its id." },
  { name: "maxPhase", tsv: "max_phase_chembl", type: "number", description: "Highest clinical phase in ChEMBL." },
  { name: "gtopdbApproved", tsv: "approved_gtopdb", type: "boolean", description: "Approved according to GtoPdb; null when GtoPdb does not list the compound.", get: (d) => d.gtopdbApproved ?? null },
  { name: "chemblApproved", tsv: "approved_chembl", type: "boolean", description: "Approved according to ChEMBL; null when ChEMBL does not list the compound.", get: (d) => d.chemblApproved ?? null },
  { name: "isApprovedDrug", tsv: "is_approved_drug", type: "boolean", description: "Approved according to GtoPdb or ChEMBL." },
  { name: "approvalSources", type: "string[]", description: "Which source states the approval." },
  { name: "isWithdrawn", type: "boolean", description: "Flagged as withdrawn in a source." },
  { name: "ligandClass", type: "string", description: "Molecule type stated by the source." },
  { name: "synonyms", tsv: "synonyms", type: "string[]", description: "Other names." },
];

export const RECORD: Field[] = [
  { name: "_id", tsv: "record_id", type: "string", description: "Record id." },
  { name: "receptorId", tsv: "receptor_id", type: "string", description: "Receptor id." },
  { name: "receptorGene", tsv: "gene", type: "string", description: "Gene symbol of the receptor." },
  { name: "receptorUniprot", tsv: "uniprot", type: "string", description: "UniProt accession of the receptor." },
  { name: "ligandId", tsv: "compound_id", type: "string", description: "Compound id." },
  { name: "ligandName", tsv: "compound_name", type: "string", description: "Compound name." },
  { name: "action", tsv: "action", type: "string", description: "Action of the compound on the receptor." },
  { name: "actionSource", tsv: "action_source", type: "string", description: "Source of the action annotation." },
  { name: "actionConflict", tsv: "action_conflict", type: "boolean", description: "Sources disagree on the action." },
  { name: "actionsAll", type: "object[]", description: "Every action annotation found, with its source." },
  { name: "assayType", tsv: "assay_type", type: "string", description: "Assay type of the record." },
  { name: "relation", tsv: "relation", type: "string", description: "Relation of the representative value (=, <, >)." },
  { name: "valueNm", tsv: "value_nM", type: "number", description: "Representative value in nM." },
  { name: "pValue", tsv: "p_value", type: "number", description: "Negative log10 of the representative value in M." },
  { name: "nMeasurements", tsv: "n_measurements", type: "integer", description: "Independent measurements behind the record." },
  { name: "nQuantitative", type: "integer", description: "Measurements with a numeric value." },
  { name: "nDocuments", tsv: "n_documents", type: "integer", description: "Distinct source documents." },
  { name: "pMin", tsv: "p_min", type: "number", description: "Lowest p value among the measurements." },
  { name: "pMax", tsv: "p_max", type: "number", description: "Highest p value among the measurements." },
  { name: "species", tsv: "species", type: "string", description: "Species of the representative measurement." },
  { name: "speciesStated", tsv: "species_stated_by_source", type: "boolean", description: "The source states the species." },
  { name: "speciesInText", tsv: "species_in_text", type: "string", description: "An animal named in the assay text when the text never names human; the species is then shown as not stated by the assay." },
  { name: "receptorState", tsv: "receptor_state", type: "string", description: "Affinity state of the receptor (high-affinity state or low-affinity state), only when the assay description words it." },
  { name: "approvalRefs", type: "object[]", description: "The source record behind the compound's approved flag: GtoPdb ligand (approved flag) or ChEMBL molecule (max_phase 4)." },
  { name: "source", tsv: "source", type: "string", description: "Source of the representative measurement." },
  { name: "sources", type: "string[]", description: "Every source that reports the record." },
  { name: "sourceRecordId", tsv: "source_record", type: "string", description: "Identifier of the record in the source." },
  { name: "sourceUrl", tsv: "source_url", type: "string", description: "Link to the record in the source." },
  { name: "referencePmids", tsv: "pmid", type: "string[]", description: "PubMed ids of the representative measurement." },
  { name: "referencePmid", type: "string", description: "First of referencePmids." },
  { name: "referenceDoi", tsv: "doi", type: "string", description: "DOI of the reference." },
  { name: "referencePatent", tsv: "patent", type: "string", description: "Patent of the reference." },
  { name: "referenceKind", tsv: "reference_kind", type: "string", description: "PubMed, DOI, patent or source record." },
  { name: "referenceYear", type: "integer", description: "Publication year of the reference." },
  { name: "referenceIsReview", type: "boolean", description: "A cited PubMed reference has the publication type Review." },
  { name: "inDefaultView", tsv: "in_default_view", type: "boolean", description: "The record is in the default view of the receptor page; the API returns all records, whatever this flag." },
  { name: "assayDescription", tsv: "assay_description", type: "string", description: "Assay description of the representative measurement." },
  { name: "cellType", type: "string", description: "Cell type of the assay." },
  { name: "tissue", type: "string", description: "Tissue of the assay." },
  { name: "measurementId", type: "string", description: "Id of the representative measurement." },
  { name: "assayId", type: "string", description: "Assay id in the source." },
  { name: "docId", type: "string", description: "Document id in the source." },
  { name: "isApprovedDrug", type: "boolean", description: "The compound is an approved drug." },
  { name: "isEndogenous", type: "boolean", description: "A source marks the compound as endogenous for this receptor." },
  { name: "isPrimaryTarget", type: "boolean", description: "A source marks the receptor as a primary target of the compound." },
  { name: "selectivity", type: "string", description: "Selectivity note from the source." },
  { name: "measurements", type: "object[]", description: "The measurements behind the record, as stored (the stored list is capped; the uncapped table is the release file measurements.tsv.gz)." },
];

export const STRUCTURE: Field[] = [
  { name: "pdbId", tsv: "pdb_id", type: "string", description: "PDB id." },
  { name: "curatedBy", tsv: "curated_by", type: "string", description: "GPCRdb; 'GPCRdb, consensus construct (not counted)' for an engineered consensus receptor filed under this receptor; or 'RCSB only (not counted)' for entries that RCSB maps to the accession and GPCRdb does not list." },
  { name: "method", tsv: "method", type: "string", description: "Experimental method." },
  { name: "resolutionA", tsv: "resolution_A", type: "number", description: "Resolution in angstrom." },
  { name: "state", tsv: "state", type: "string", description: "Receptor state." },
  { name: "publicationDate", tsv: "publication_date", type: "string", description: "Publication date (release date for RCSB-only entries)." },
  { name: "preferredChain", tsv: "preferred_chain", type: "string", description: "Preferred chain." },
  { name: "rcsbStatus", tsv: "rcsb_status", type: "string", description: "Whether RCSB holds the entry and maps it to this accession." },
  { name: "rcsbClass", tsv: "rcsb_class", type: "string", description: "For a GPCRdb entry that RCSB does not map to the accession: consensus construct, human receptor construct without accession, receptor entity mapped to another accession, or unresolved." },
  { name: "rcsbNote", tsv: "rcsb_note", type: "string", description: "What RCSB holds for the entry's receptor entity, quoted." },
  { name: "publicationUrl", type: "string", description: "Link to the publication." },
  { name: "ligands", type: "object[]", description: "Ligands in the structure." },
];

export const DISEASE: Field[] = [
  { name: "diseaseId", tsv: "disease_id", type: "string", description: "Disease id." },
  { name: "name", tsv: "disease", type: "string", description: "Disease name." },
  { name: "score", tsv: "score", type: "number", description: "Open Targets association score." },
  { name: "release", tsv: "open_targets_release", type: "string", description: "Open Targets release the score was read from." },
  { name: "therapeuticAreas", type: "string[]", description: "Therapeutic areas." },
  { name: "evidence", type: "object", description: "Score per evidence type." },
  { name: "source", type: "string", description: "Source of the association." },
];

export const EXPRESSION: Field[] = [
  { name: "tissue", tsv: "tissue", type: "string", description: "Tissue." },
  { name: "organSystem", tsv: "organ_system", type: "string", description: "Organ system." },
  { name: "value", tsv: "nTPM", type: "number", description: "Expression value." },
  { name: "unit", type: "string", description: "Unit of the value." },
  { name: "source", type: "string", description: "Source of the value." },
];

export const VARIANT: Field[] = [
  { name: "variationId", tsv: "clinvar_variation_id", type: "string", description: "ClinVar variation id." },
  { name: "receptorId", tsv: "receptor_id", type: "string", description: "Receptor id." },
  { name: "gene", tsv: "gene", type: "string", description: "Gene symbol." },
  { name: "name", tsv: "name", type: "string", description: "Variant name." },
  { name: "type", tsv: "type", type: "string", description: "Variant type." },
  { name: "significance", tsv: "classification", type: "string", description: "Clinical significance as stated by ClinVar." },
  { name: "significanceGroup", tsv: "classification_group", type: "string", description: "Significance group; the value the significance filter matches." },
  { name: "reviewStatus", tsv: "review_status", type: "string", description: "ClinVar review status." },
  { name: "lastEvaluated", tsv: "last_evaluated", type: "string", description: "Date of the last evaluation." },
  { name: "conditions", tsv: "conditions", type: "string[]", description: "Conditions (the stored list holds at most eight)." },
  { name: "dbsnp", tsv: "dbsnp", type: "string", description: "dbSNP id." },
  { name: "vcf", tsv: "grch38_vcf", type: "string", description: "GRCh38 chromosome-position-reference-alternate." },
  { name: "gnomadAf", tsv: "gnomad_af", type: "number", description: "gnomAD allele frequency; null when the variant was not matched." },
  { name: "gnomadChecked", type: "boolean", description: "gnomAD was queried for the gene of this variant." },
  { name: "origin", type: "string", description: "Allele origin." },
  { name: "source", type: "string", description: "Source of the variant." },
];

export const REFERENCE: Field[] = [
  { name: "pmid", tsv: "pmid", type: "string", description: "PubMed id." },
  { name: "firstAuthor", tsv: "first_author", type: "string", description: "First author." },
  { name: "authorCount", tsv: "author_count", type: "integer", description: "Number of authors." },
  { name: "title", tsv: "title", type: "string", description: "Title." },
  { name: "journal", tsv: "journal", type: "string", description: "Journal." },
  { name: "year", tsv: "year", type: "integer", description: "Publication year." },
  { name: "doi", tsv: "doi", type: "string", description: "DOI." },
  { name: "receptorCount", tsv: "receptors_citing", type: "integer", description: "Receptors with a record that cites the reference." },
  { name: "pubTypes", type: "string[]", description: "PubMed publication types." },
];

export const RECEPTOR_REFERENCE: Field[] = [
  ...REFERENCE,
  { name: "nRecords", tsv: "records_citing", type: "integer", description: "Records of this receptor that cite the reference." },
];

export const RESIDUE: Field[] = [
  { name: "sequenceNumber", tsv: "sequence_number", type: "integer", description: "Position in the receptor sequence." },
  { name: "aminoAcid", tsv: "amino_acid", type: "string", description: "One-letter amino acid." },
  { name: "segment", tsv: "segment", type: "string", description: "Protein segment." },
  { name: "genericNumber", tsv: "generic_number", type: "string", description: "GPCRdb generic residue number." },
  { name: "scheme", tsv: "scheme", type: "string", description: "Numbering scheme of the receptor." },
];

export const COMPOUND_RECEPTOR: Field[] = [
  { name: "receptorId", type: "string", description: "Receptor id." },
  { name: "gene", type: "string", description: "Gene symbol." },
  { name: "name", type: "string", description: "Receptor name." },
  { name: "uniprot", type: "string", description: "UniProt accession." },
  { name: "nRecords", type: "integer", description: "Records of the compound on this receptor." },
  { name: "maxPValue", type: "number", description: "Highest p value among those records." },
];

export const RELEASE_FILE: Field[] = [
  { name: "file", type: "string", description: "File name." },
  { name: "rows", type: "integer", description: "Data rows (documents for the JSON file)." },
  { name: "bytes", type: "integer", description: "File size in bytes." },
  { name: "sha256", type: "string", description: "SHA-256 of the file." },
  { name: "url", type: "string", description: "Download address." },
];

export const RELEASE_ENTRY: Field[] = [
  { name: "id", type: "string", description: "Release id." },
  { name: "builtAt", type: "string", description: "Build time (ISO 8601, UTC)." },
  { name: "gitCommit", type: "string", description: "Commit of the pipeline that built the release." },
  { name: "license", type: "string", description: "License of the release." },
  { name: "doi", type: "string", description: "DOI of the archived deposit; null when none is recorded." },
  { name: "sources", type: "object", description: "Upstream version read by each pipeline stage." },
  { name: "counts", type: "object", description: "Counts recorded at build time." },
  { name: "reports", type: "object", description: "Build reports of every stage: what was merged, withheld and mapped, with the rule and the count." },
  { name: "files", type: "object[]", description: "Files of the release: file, rows, bytes, sha256, url." },
];

/** TSV text of a list. Booleans are 1/0, lists are joined with "|", absent values are empty. */
export function toTsv(fields: Field[], docs: Doc[]): string {
  const cols = fields.filter((f) => f.tsv);
  const cell = (value: unknown): string => {
    if (value === null || value === undefined) return "";
    if (typeof value === "boolean") return value ? "1" : "0";
    if (Array.isArray(value)) return value.filter((v) => v !== null && v !== "").map(String).join("|");
    if (typeof value === "object") return JSON.stringify(value);
    return String(value);
  };
  const clean = (text: string) => text.replace(/[\t\r\n]+/g, " ");
  const lines = [cols.map((f) => f.tsv as string).join("\t")];
  for (const doc of docs) lines.push(cols.map((f) => clean(cell(fieldValue(f, doc)))).join("\t"));
  return lines.join("\n") + "\n";
}
