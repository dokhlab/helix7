/**
 * The endpoint registry: the single description of the public API.
 *
 * The request dispatcher, the /api/v1 index, the OpenAPI document and the
 * /docs/api page are all generated from this list. An endpoint that is not
 * listed here does not exist; a parameter that is not listed is rejected.
 */
import { DEFAULT_LIMIT, MAX_LIMIT } from "./config";
import {
  COMPOUND, COMPOUND_RECEPTOR, DISEASE, EXPRESSION, RECEPTOR_REFERENCE, RECEPTOR_SUMMARY, RECORD,
  REFERENCE, RELEASE_ENTRY, RESIDUE, STRUCTURE, VARIANT, type Field,
} from "./fields";

export type ParamType = "string" | "integer" | "number" | "boolean";

export interface Param {
  name: string;
  in: "path" | "query";
  type: ParamType;
  description: string;
  /** Inclusive bounds for numeric parameters. */
  min?: number;
  max?: number;
  default?: number | string;
  /** Allowed values for string parameters. */
  enum?: string[];
  /** Regular expression a string value must match in full. */
  pattern?: string;
}

export interface FieldGroup {
  title: string;
  fields: Field[];
  note?: string;
}

export interface Endpoint {
  id: string;
  /** Path below /api/v1, with {name} for path parameters. "" is the index. */
  path: string;
  summary: string;
  description?: string;
  params: Param[];
  /** list = paginated envelope; object = { release, data }; raw = the document itself. */
  kind: "list" | "object" | "raw";
  /** TSV output is available (list endpoints with flat rows). */
  tsv: boolean;
  /** Fields of one list item, or of the object in `data`. */
  fields: FieldGroup[];
  /** Example request, below /api/v1. */
  example: string;
}

const RECEPTOR_ID: Param = {
  name: "id", in: "path", type: "string",
  description: "Receptor id (drd2_human), gene symbol (DRD2) or UniProt accession (P14416); case-insensitive.",
};

const PAGING: Param[] = [
  { name: "limit", in: "query", type: "integer", min: 1, max: MAX_LIMIT, default: DEFAULT_LIMIT, description: "Number of items to return." },
  { name: "offset", in: "query", type: "integer", min: 0, default: 0, description: "Number of items to skip." },
];
const FORMAT_LIST: Param = {
  name: "format", in: "query", type: "string", enum: ["json", "tsv"], default: "json",
  description: "Output format. The Accept header text/tab-separated-values selects tsv as well.",
};
const FORMAT_JSON: Param = {
  name: "format", in: "query", type: "string", enum: ["json"], default: "json", description: "Output format; JSON only.",
};

const RECORD_FILTERS: Param[] = [
  { name: "assay_type", in: "query", type: "string", description: "Assay type, exact match." },
  { name: "action", in: "query", type: "string", description: "Action, exact match." },
  { name: "source", in: "query", type: "string", description: "Source of the representative measurement, exact match." },
  { name: "default_view", in: "query", type: "boolean", description: "true: only records in the default view of the receptor page; false: only the others. Without it, all records are returned." },
  { name: "approved", in: "query", type: "boolean", description: "true: records of approved drugs only; false: all other records." },
  { name: "min_p", in: "query", type: "number", description: "Lowest p value (inclusive). Records without a p value are excluded." },
  { name: "max_p", in: "query", type: "number", description: "Highest p value (inclusive). Records without a p value are excluded." },
];
const COMPOUND_FILTER: Param = { name: "compound", in: "query", type: "string", description: "Compound id, exact match." };

function list(e: Omit<Endpoint, "kind" | "tsv" | "params"> & { params?: Param[]; tsv?: boolean }): Endpoint {
  const tsv = e.tsv ?? true;
  return { ...e, kind: "list", tsv, params: [...(e.params ?? []), ...PAGING, tsv ? FORMAT_LIST : FORMAT_JSON] };
}
function object(e: Omit<Endpoint, "kind" | "tsv" | "params"> & { params?: Param[]; kind?: "object" | "raw" }): Endpoint {
  return { ...e, kind: e.kind ?? "object", tsv: false, params: [...(e.params ?? []), FORMAT_JSON] };
}

const RECORD_ORDER = "Ordered by p value, highest first (records without a value last), then by record id, descending.";

export const ENDPOINTS: Endpoint[] = [
  object({
    id: "index", path: "", example: "",
    summary: "Release served, upstream versions and the list of endpoints.",
    fields: [{
      title: "data",
      fields: [
        { name: "release", type: "object", description: "Release served: id, builtAt, gitCommit, license. null when the database holds no manifest." },
        { name: "sources", type: "object", description: "Upstream version read by each pipeline stage." },
        { name: "endpoints", type: "object[]", description: "Every endpoint: path, summary, kind, tsv, parameters, example." },
        { name: "rateLimit", type: "object", description: "The limit enforced: requestsPerMinute, burst." },
        { name: "pagination", type: "object", description: "defaultLimit and maxLimit of list endpoints." },
        { name: "documentation", type: "string", description: "Path of the documentation page." },
        { name: "openapi", type: "string", description: "Path of the OpenAPI document." },
        { name: "downloads", type: "string", description: "Path of the download page." },
      ],
    }],
  }),
  object({
    id: "release", path: "/release", example: "/release",
    summary: "Manifest of the release served: identifier, upstream versions, counts, build reports.",
    fields: [{
      title: "data",
      fields: [
        { name: "release", type: "object", description: "id, builtAt, gitCommit, license." },
        { name: "sources", type: "object", description: "One entry per upstream source: version, retrievedAt and source-specific keys." },
        { name: "counts", type: "object", description: "Counts recorded at build time." },
        { name: "reports", type: "object", description: "Build reports of every stage: what was merged, withheld and mapped, with the rule and the count." },
      ],
    }],
  }),
  list({
    id: "releases", path: "/releases", example: "/releases", tsv: false,
    summary: "Every release in the archive, newest first, each with its files.",
    fields: [{ title: "item", fields: RELEASE_ENTRY }],
  }),
  list({
    id: "receptors", path: "/receptors", example: "/receptors?class=A&tdl=Tclin&limit=5",
    summary: "Receptors, ordered by gene symbol.",
    params: [
      { name: "class", in: "query", type: "string", description: "GPCR class code, exact match." },
      { name: "family", in: "query", type: "string", description: "Receptor family name or family slug, exact match." },
      { name: "tdl", in: "query", type: "string", description: "Target development level, exact match." },
      { name: "olfactory", in: "query", type: "boolean", description: "true: olfactory receptors only; false: all others." },
      { name: "orphan", in: "query", type: "boolean", description: "true: orphan receptors only; false: all others." },
      { name: "q", in: "query", type: "string", description: "Text search: substring of the gene symbol, the name or the normalized search vocabulary (names and synonyms), or an exact UniProt accession." },
    ],
    fields: [{ title: "item", fields: RECEPTOR_SUMMARY }],
  }),
  object({
    id: "receptor", path: "/receptors/{id}", example: "/receptors/DRD2", params: [RECEPTOR_ID],
    summary: "One receptor: the full stored document.",
    fields: [{
      title: "data", fields: [],
      note: "The stored receptor document, unchanged: the same object as the receptor's entry in the release file helix7-<release>.json.gz. It includes the sequence, classification, structures, expression, diseases and key references.",
    }],
  }),
  list({
    id: "receptor-records", path: "/receptors/{id}/records", example: "/receptors/DRD2/records?assay_type=Ki&min_p=9&limit=5",
    summary: "Records of one receptor: one per compound and assay type.",
    description: RECORD_ORDER,
    params: [RECEPTOR_ID, ...RECORD_FILTERS, COMPOUND_FILTER],
    fields: [{ title: "item", fields: RECORD }],
  }),
  list({
    id: "receptor-structures", path: "/receptors/{id}/structures", example: "/receptors/DRD2/structures",
    summary: "Structures of one receptor: the GPCRdb-curated entries, then the RCSB-only entries.",
    params: [RECEPTOR_ID], fields: [{ title: "item", fields: STRUCTURE }],
  }),
  list({
    id: "receptor-diseases", path: "/receptors/{id}/diseases", example: "/receptors/DRD2/diseases?limit=5",
    summary: "Disease associations stored for one receptor, in stored order.",
    params: [RECEPTOR_ID], fields: [{ title: "item", fields: DISEASE }],
  }),
  list({
    id: "receptor-expression", path: "/receptors/{id}/expression", example: "/receptors/DRD2/expression?limit=5",
    summary: "Tissue expression of one receptor, in stored order.",
    params: [RECEPTOR_ID], fields: [{ title: "item", fields: EXPRESSION }],
  }),
  list({
    id: "receptor-variants", path: "/receptors/{id}/variants", example: "/receptors/DRD2/variants?limit=5",
    summary: "ClinVar variants of one receptor, ordered by variation id.",
    params: [RECEPTOR_ID, { name: "significance", in: "query", type: "string", description: "Significance group, exact match." }],
    fields: [{ title: "item", fields: VARIANT }],
  }),
  list({
    id: "receptor-references", path: "/receptors/{id}/references", example: "/receptors/DRD2/references?limit=5",
    summary: "PubMed references cited by the records of one receptor.",
    description: "Ordered by the number of records citing the reference (highest first), then year (newest first), then PubMed id (highest first).",
    params: [RECEPTOR_ID], fields: [{ title: "item", fields: RECEPTOR_REFERENCE }],
  }),
  list({
    id: "receptor-residues", path: "/receptors/{id}/residues", example: "/receptors/DRD2/residues?limit=5",
    summary: "Residue table of one receptor with GPCRdb generic numbers, in sequence order.",
    params: [RECEPTOR_ID], fields: [{ title: "item", fields: RESIDUE }],
  }),
  list({
    id: "compounds", path: "/compounds", example: "/compounds?q=haloperidol&limit=5",
    summary: "Compounds, ordered by compound id.",
    params: [
      { name: "q", in: "query", type: "string", description: "Substring of the compound name, case-insensitive. Synonyms are not searched." },
      { name: "approved", in: "query", type: "boolean", description: "true: approved drugs only; false: all others." },
      { name: "inchikey", in: "query", type: "string", pattern: "[A-Za-z]{14}-[A-Za-z]{10}-[A-Za-z]", description: "InChIKey, exact match." },
      { name: "chembl", in: "query", type: "string", pattern: "(?:CHEMBL|chembl)[0-9]+", description: "ChEMBL molecule id (CHEMBL54)." },
      { name: "pubchem", in: "query", type: "integer", min: 1, description: "PubChem compound id." },
      { name: "gtopdb", in: "query", type: "integer", min: 1, description: "GtoPdb ligand id." },
    ],
    fields: [{ title: "item", fields: COMPOUND }],
  }),
  object({
    id: "compound", path: "/compounds/{id}", example: "/compounds/{compound-id}",
    summary: "One compound and the receptors it has records on.",
    params: [{ name: "id", in: "path", type: "string", description: "Compound id, as returned by /compounds (URL-encode it)." }],
    fields: [
      { title: "data", fields: [...COMPOUND, { name: "receptors", type: "object[]", description: "Receptors the compound has records on, ordered by gene symbol." }] },
      { title: "data.receptors[]", fields: COMPOUND_RECEPTOR },
    ],
  }),
  list({
    id: "records", path: "/records", example: "/records?receptor=DRD2&approved=true&limit=5",
    summary: "Records across all receptors.",
    description: "Ordered by record id; with the receptor parameter, by p value, highest first (records without a value last), then by record id, descending. Filters that no index covers (assay_type, source, approved, default_view, min_p, max_p and pmid, when given without receptor or compound) read the whole table and can take several seconds.",
    params: [
      { name: "receptor", in: "query", type: "string", description: "Receptor id, gene symbol or UniProt accession; a value that matches no receptor is an error (400)." },
      COMPOUND_FILTER,
      { name: "pmid", in: "query", type: "string", pattern: "[1-9][0-9]{0,8}", description: "PubMed id cited by the record." },
      ...RECORD_FILTERS,
    ],
    fields: [{ title: "item", fields: RECORD }],
  }),
  object({
    id: "reference", path: "/references/{pmid}", example: "/references/{pmid}",
    summary: "One PubMed reference cited by a record.",
    params: [{ name: "pmid", in: "path", type: "string", pattern: "[1-9][0-9]{0,8}", description: "PubMed id." }],
    fields: [{ title: "data", fields: REFERENCE }],
  }),
  object({
    id: "openapi", path: "/openapi.json", example: "/openapi.json", kind: "raw",
    summary: "OpenAPI 3.1 description of this API, generated from the endpoint registry.",
    fields: [{ title: "document", fields: [], note: "An OpenAPI 3.1 document." }],
  }),
];

export type EndpointId = string;

export interface Match {
  endpoint: Endpoint;
  pathParams: Record<string, string>;
}

/** Find the endpoint for the path segments below /api/v1. */
export function matchEndpoint(segments: string[]): Match | null {
  for (const endpoint of ENDPOINTS) {
    const parts = endpoint.path.split("/").filter(Boolean);
    if (parts.length !== segments.length) continue;
    const pathParams: Record<string, string> = {};
    let ok = true;
    for (let i = 0; i < parts.length; i++) {
      const m = /^\{(\w+)\}$/.exec(parts[i]);
      if (m) pathParams[m[1]] = segments[i];
      else if (parts[i] !== segments[i]) { ok = false; break; }
    }
    if (ok) return { endpoint, pathParams };
  }
  return null;
}
