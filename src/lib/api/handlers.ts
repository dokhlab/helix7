/** One handler per registry endpoint. A handler returns rows; the dispatcher formats them. */
import "server-only";
import { API_BASE, DEFAULT_LIMIT, MAX_LIMIT, RATE_LIMIT_BURST, RATE_LIMIT_PER_MINUTE } from "./config";
import * as db from "./db";
import { badParam, notFound, type ParamValues } from "./http";
import { buildOpenApi } from "./openapi";
import { ENDPOINTS, type Endpoint } from "./registry";
import { downloadPath, listReleases } from "./releases";

type Row = Record<string, any>;

export interface Context {
  params: ParamValues;
  /** Scheme and host the request was addressed to, for absolute links. */
  origin: string;
}

export type Result =
  | { kind: "list"; rows: Row[]; total: number }
  | { kind: "object"; data: Row }
  | { kind: "raw"; body: Row };

type Handler = (ctx: Context) => Promise<Result>;

const limitOf = (p: ParamValues) => p.limit as number;
const offsetOf = (p: ParamValues) => p.offset as number;
const opt = <T>(v: unknown) => (v === undefined ? undefined : (v as T));

async function receptorOr404(value: unknown): Promise<db.ReceptorKey> {
  const key = await db.resolveReceptor(String(value));
  if (!key) throw notFound(`no receptor has the id, gene symbol or UniProt accession '${value}'`);
  return key;
}

function recordFilters(p: ParamValues): db.RecordFilters {
  const minP = opt<number>(p.min_p);
  const maxP = opt<number>(p.max_p);
  if (minP !== undefined && maxP !== undefined && minP > maxP) throw badParam("parameter 'min_p' is greater than 'max_p'");
  return {
    compound: opt<string>(p.compound), pmid: opt<string>(p.pmid), assayType: opt<string>(p.assay_type),
    action: opt<string>(p.action), source: opt<string>(p.source), approved: opt<boolean>(p.approved), defaultView: opt<boolean>(p.default_view), minP, maxP,
  };
}

/** A list stored inside the receptor document, paged in memory. */
function slice(items: Row[], p: ParamValues): Result {
  return { kind: "list", rows: items.slice(offsetOf(p), offsetOf(p) + limitOf(p)), total: items.length };
}

async function receptorDoc(p: ParamValues): Promise<Row> {
  const key = await receptorOr404(p.id);
  const doc = await db.getReceptorDoc(key.id);
  if (!doc) throw notFound(`receptor '${key.id}' has no stored document`);
  return doc;
}

export function endpointIndex(endpoints: Endpoint[] = ENDPOINTS) {
  return endpoints.map((e) => ({
    path: `${API_BASE}${e.path}`,
    summary: e.summary,
    kind: e.kind,
    tsv: e.tsv,
    parameters: e.params.map(({ name, in: where, type, description, min, max, default: dflt, enum: allowed }) => ({
      name, in: where, type, description,
      ...(min !== undefined ? { min } : {}), ...(max !== undefined ? { max } : {}),
      ...(dflt !== undefined ? { default: dflt } : {}), ...(allowed ? { enum: allowed } : {}),
    })),
    example: `${API_BASE}${e.example}`,
  }));
}

const HANDLERS: Record<string, Handler> = {
  index: async () => {
    const manifest = await db.getManifest();
    return {
      kind: "object",
      data: {
        release: manifest?.release ?? null,
        sources: manifest?.sources ?? null,
        endpoints: endpointIndex(),
        rateLimit: { requestsPerMinute: RATE_LIMIT_PER_MINUTE, burst: RATE_LIMIT_BURST },
        pagination: { defaultLimit: DEFAULT_LIMIT, maxLimit: MAX_LIMIT },
        documentation: "/docs/api",
        openapi: `${API_BASE}/openapi.json`,
        downloads: "/download",
      },
    };
  },

  release: async () => {
    const manifest = await db.getManifest();
    if (!manifest?.release) throw notFound("the database holds no release manifest");
    return { kind: "object", data: { release: manifest.release, sources: manifest.sources ?? {}, counts: manifest.counts ?? {}, reports: manifest.reports ?? {} } };
  },

  releases: async ({ params, origin }) => {
    const all = listReleases().releases.map((r) => ({
      ...r,
      files: r.files.map((f) => ({ ...f, url: `${origin}${downloadPath(r.id, f.file)}` })),
    }));
    return slice(all, params);
  },

  receptors: async ({ params: p }) => {
    const page = await db.listReceptors(
      { classCode: opt(p.class), family: opt(p.family), tdl: opt(p.tdl), olfactory: opt(p.olfactory), orphan: opt(p.orphan), q: opt(p.q) },
      limitOf(p), offsetOf(p),
    );
    return { kind: "list", ...page };
  },

  receptor: async ({ params }) => ({ kind: "object", data: await receptorDoc(params) }),

  "receptor-records": async ({ params: p }) => {
    const key = await receptorOr404(p.id);
    return { kind: "list", ...(await db.listRecords({ ...recordFilters(p), receptorId: key.id }, limitOf(p), offsetOf(p))) };
  },

  "receptor-structures": async ({ params }) => {
    const doc = await receptorDoc(params);
    // A consensus construct that GPCRdb files under the receptor is listed and not counted.
    const curated = (doc.structures ?? []).map((s: Row) => ({
      ...s, curatedBy: s.nativeReceptor === false ? "GPCRdb, consensus construct (not counted)" : "GPCRdb",
    }));
    // RCSB-only entries: mapped to the accession at RCSB, not listed by GPCRdb, not counted.
    const other = (doc.otherPdbEntries ?? []).map((s: Row) => ({
      pdbId: s.pdbId, curatedBy: "RCSB only (not counted)", method: s.method ?? null,
      publicationDate: s.releaseDate ?? null, rcsbStatus: "at RCSB, mapped to this UniProt accession",
    }));
    return slice([...curated, ...other], params);
  },

  "receptor-diseases": async ({ params }) => slice((await receptorDoc(params)).diseases ?? [], params),
  "receptor-expression": async ({ params }) => slice((await receptorDoc(params)).expression ?? [], params),

  "receptor-variants": async ({ params: p }) => {
    const key = await receptorOr404(p.id);
    return { kind: "list", ...(await db.listVariants(key.id, opt(p.significance), limitOf(p), offsetOf(p))) };
  },

  "receptor-references": async ({ params: p }) => {
    const key = await receptorOr404(p.id);
    return { kind: "list", ...(await db.listReceptorReferences(key.id, limitOf(p), offsetOf(p))) };
  },

  "receptor-residues": async ({ params: p }) => {
    const key = await receptorOr404(p.id);
    const table = await db.getResidues(key.id);
    const rows = (table?.residues ?? []).map((r) => ({
      sequenceNumber: r[0], aminoAcid: r[1], segment: r[2] ?? null, genericNumber: r[3] ?? null, scheme: table?.scheme ?? null,
    }));
    return slice(rows, p);
  },

  compounds: async ({ params: p }) => {
    const page = await db.listCompounds(
      { q: opt(p.q), approved: opt(p.approved), inchikey: opt(p.inchikey), chembl: opt(p.chembl), pubchem: opt(p.pubchem), gtopdb: opt(p.gtopdb) },
      limitOf(p), offsetOf(p),
    );
    return { kind: "list", ...page };
  },

  compound: async ({ params: p }) => {
    const doc = await db.getCompound(String(p.id));
    if (!doc) throw notFound(`no compound has the id '${p.id}'`);
    return { kind: "object", data: { ...doc, receptors: await db.compoundReceptors(String(doc._id ?? p.id)) } };
  },

  records: async ({ params: p }) => {
    const filters = recordFilters(p);
    if (p.receptor !== undefined) {
      const key = await db.resolveReceptor(String(p.receptor));
      if (!key) throw badParam(`parameter 'receptor': no receptor has the id, gene symbol or UniProt accession '${p.receptor}'`);
      filters.receptorId = key.id;
    }
    return { kind: "list", ...(await db.listRecords(filters, limitOf(p), offsetOf(p))) };
  },

  reference: async ({ params: p }) => {
    const doc = await db.getReference(String(p.pmid));
    if (!doc) throw notFound(`no record cites PubMed id '${p.pmid}'`);
    return { kind: "object", data: doc };
  },

  openapi: async ({ origin }) => ({ kind: "raw", body: buildOpenApi(origin, (await db.getManifest())?.release?.id ?? null) }),
};

// Fail at start-up, not at request time, when the registry and the handlers disagree.
for (const e of ENDPOINTS) if (!HANDLERS[e.id]) throw new Error(`endpoint '${e.id}' has no handler`);
for (const id of Object.keys(HANDLERS)) if (!ENDPOINTS.some((e) => e.id === id)) throw new Error(`handler '${id}' is not in the registry`);

export function handlerFor(endpoint: Endpoint): Handler {
  return HANDLERS[endpoint.id];
}
