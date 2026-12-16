/** Read-only data access of the public API. Every statement is parameterized. */
import "server-only";
import pool from "../mongo";
import { normalizeSearch } from "../fuzzySearch";
import { ApiError } from "./http";

// mysql2's generic execute overload varies between driver minor versions.
const sqlPool: any = pool;
type Row = Record<string, any>;

const CONNECTION_ERRORS = new Set([
  "ECONNREFUSED", "ENOTFOUND", "ETIMEDOUT", "EHOSTUNREACH", "ECONNRESET", "EAI_AGAIN",
  "PROTOCOL_CONNECTION_LOST", "ER_ACCESS_DENIED_ERROR", "ER_DBACCESS_DENIED_ERROR", "ER_BAD_DB_ERROR", "ER_CON_COUNT_ERROR",
]);

async function query(sql: string, params: unknown[] = []): Promise<Row[]> {
  try {
    const [rows] = await sqlPool.execute(sql, params);
    return rows as Row[];
  } catch (err: any) {
    console.error("[api] database error:", err?.code, err?.message);
    if (CONNECTION_ERRORS.has(err?.code)) throw new ApiError(503, "database_unavailable", "the database is not reachable");
    throw new ApiError(500, "internal_error", "the query could not be completed");
  }
}

/** Stored JSON arrives as a string; values built by MariaDB JSON functions can arrive as a Buffer or an object. */
function parse<T = Row>(value: unknown): T | null {
  if (value === null || value === undefined || value === "") return null;
  if (Buffer.isBuffer(value)) value = value.toString("utf8");
  if (typeof value !== "string") return value as T;
  try { return JSON.parse(value) as T; } catch { return null; }
}

const likeEscape = (s: string) => s.replace(/[\\%_]/g, (c) => `\\${c}`);

export interface Page<T = Row> { rows: T[]; total: number }

async function count(sql: string, params: unknown[]): Promise<number> {
  const rows = await query(sql, params);
  return Number(rows[0]?.total ?? 0);
}

/* ---------------------------- manifest ---------------------------- */

export interface Manifest {
  release?: { id?: string; builtAt?: string; gitCommit?: string | null; license?: string; doi?: string };
  sources?: Record<string, Row>;
  counts?: Record<string, unknown>;
  reports?: Row;
}

const cache: { manifest?: { at: number; value: Manifest | null } } = ((globalThis as any).__helix7ApiCache ??= {});
const MANIFEST_TTL_MS = 30_000;

/** The manifest of the release loaded in the database; null when the database holds none. */
export async function getManifest(): Promise<Manifest | null> {
  const hit = cache.manifest;
  if (hit && Date.now() - hit.at < MANIFEST_TTL_MS) return hit.value;
  const rows = await query("SELECT payload_json FROM singleton_json WHERE id = 'manifest' LIMIT 1");
  const value = parse<Manifest>(rows[0]?.payload_json);
  cache.manifest = { at: Date.now(), value };
  return value;
}

/** Release id for response headers; never throws. */
export async function releaseId(): Promise<string | null> {
  try { return (await getManifest())?.release?.id ?? null; } catch { return null; }
}

/* ---------------------------- receptors ---------------------------- */

export interface ReceptorKey { id: string; gene: string; uniprot: string }

/** Resolve a receptor id, gene symbol or UniProt accession (case-insensitive). */
export async function resolveReceptor(value: string): Promise<ReceptorKey | null> {
  const upper = value.toUpperCase();
  const rows = await query(
    `SELECT id, gene, uniprot FROM receptors
      WHERE id = ? OR UPPER(gene) = ? OR UPPER(uniprot) = ?
      ORDER BY (id = ?) DESC, (UPPER(gene) = ?) DESC, id ASC LIMIT 1`,
    [value.toLowerCase(), upper, upper, value.toLowerCase(), upper],
  );
  return rows[0] ? { id: rows[0].id, gene: rows[0].gene, uniprot: rows[0].uniprot } : null;
}

export interface ReceptorFilters {
  classCode?: string; family?: string; tdl?: string; olfactory?: boolean; orphan?: boolean; q?: string;
}

export async function listReceptors(f: ReceptorFilters, limit: number, offset: number): Promise<Page> {
  const where: string[] = [];
  const params: unknown[] = [];
  if (f.classCode !== undefined) { where.push("class_code = ?"); params.push(f.classCode); }
  if (f.family !== undefined) { where.push("(family = ? OR family_slug = ?)"); params.push(f.family, f.family); }
  if (f.tdl !== undefined) { where.push("dev_tdl = ?"); params.push(f.tdl); }
  if (f.olfactory !== undefined) { where.push("is_olfactory = ?"); params.push(f.olfactory ? 1 : 0); }
  if (f.orphan !== undefined) { where.push("is_orphan = ?"); params.push(f.orphan ? 1 : 0); }
  if (f.q !== undefined) {
    const like = `%${likeEscape(f.q)}%`;
    const norm = normalizeSearch(f.q);
    const clauses = ["gene LIKE ?", "name LIKE ?", "UPPER(uniprot) = ?"];
    params.push(like, like, f.q.toUpperCase());
    if (norm) { clauses.push("search_norm LIKE ?"); params.push(`%${likeEscape(norm)}%`); }
    where.push(`(${clauses.join(" OR ")})`);
  }
  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = await query(
    `SELECT id, gene, name, uniprot, class_code, class_name, grafs, family, family_slug, is_olfactory,
            is_orphan, structure_count, has_experimental_structure, ligand_count, approved_drug_count,
            disease_count, dev_score, dev_tdl
       FROM receptors ${whereSql} ORDER BY gene ASC, id ASC LIMIT ? OFFSET ?`,
    [...params, limit, offset],
  );
  return { rows, total: await count(`SELECT COUNT(*) AS total FROM receptors ${whereSql}`, params) };
}

export async function getReceptorDoc(id: string): Promise<Row | null> {
  const rows = await query("SELECT payload_json FROM receptors WHERE id = ? LIMIT 1", [id]);
  return parse(rows[0]?.payload_json);
}

/* ----------------------------- records ----------------------------- */

export interface RecordFilters {
  receptorId?: string; compound?: string; pmid?: string; assayType?: string; action?: string;
  source?: string; approved?: boolean; defaultView?: boolean; minP?: number; maxP?: number;
}

export async function listRecords(f: RecordFilters, limit: number, offset: number): Promise<Page> {
  const where: string[] = [];
  const params: unknown[] = [];
  if (f.receptorId !== undefined) { where.push("receptor_id = ?"); params.push(f.receptorId); }
  if (f.compound !== undefined) { where.push("ligand_id = ?"); params.push(f.compound); }
  if (f.assayType !== undefined) { where.push("assay_type = ?"); params.push(f.assayType); }
  if (f.action !== undefined) { where.push("action = ?"); params.push(f.action); }
  if (f.source !== undefined) { where.push("source = ?"); params.push(f.source); }
  if (f.approved !== undefined) { where.push("is_approved_drug = ?"); params.push(f.approved ? 1 : 0); }
  if (f.defaultView !== undefined) { where.push("default_view = ?"); params.push(f.defaultView ? 1 : 0); }
  if (f.minP !== undefined) { where.push("p_value >= ?"); params.push(f.minP); }
  if (f.maxP !== undefined) { where.push("p_value <= ?"); params.push(f.maxP); }
  if (f.pmid !== undefined) {
    // The LIKE narrows the scan; JSON_CONTAINS decides (the id must be an element of referencePmids).
    where.push("payload_json LIKE ? AND JSON_CONTAINS(JSON_EXTRACT(payload_json, '$.referencePmids'), JSON_QUOTE(?))");
    params.push(`%"${f.pmid}"%`, f.pmid);
  }
  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";
  // Within one receptor: p value, highest first (NULL sorts last in descending order), read
  // backward from the (receptor_id, p_value) index. Across receptors: primary-key order.
  const order = (t: string) => (f.receptorId !== undefined ? `${t}p_value DESC, ${t}id DESC` : `${t}id ASC`);
  if (f.pmid !== undefined) {
    // No index covers referencePmids, so this filter reads the table: do it once, for the ids,
    // and take both the total and the page from that one result.
    const ids = (await query(`SELECT id FROM bioactivities ${whereSql} ORDER BY ${order("")}`, params)).map((r) => r.id as string);
    const pageIds = ids.slice(offset, offset + limit);
    if (!pageIds.length) return { rows: [], total: ids.length };
    const docs = await query(
      `SELECT id, payload_json FROM bioactivities WHERE id IN (${pageIds.map(() => "?").join(",")})`, pageIds,
    );
    const byId = new Map(docs.map((r) => [r.id as string, parse(r.payload_json)]));
    return { rows: pageIds.map((id) => byId.get(id)).filter(Boolean) as Row[], total: ids.length };
  }
  const rows = await query(
    `SELECT b.payload_json
       FROM (SELECT id FROM bioactivities ${whereSql} ORDER BY ${order("")} LIMIT ? OFFSET ?) k
       JOIN bioactivities b ON b.id = k.id
      ORDER BY ${order("b.")}`,
    [...params, limit, offset],
  );
  return {
    rows: rows.map((r) => parse(r.payload_json)).filter(Boolean) as Row[],
    total: await count(`SELECT COUNT(*) AS total FROM bioactivities ${whereSql}`, params),
  };
}

/* ----------------------- variants, references ----------------------- */

export async function listVariants(receptorId: string, significance: string | undefined, limit: number, offset: number): Promise<Page> {
  const where = ["receptor_id = ?"];
  const params: unknown[] = [receptorId];
  if (significance !== undefined) { where.push("significance = ?"); params.push(significance); }
  const whereSql = `WHERE ${where.join(" AND ")}`;
  const rows = await query(
    `SELECT payload_json FROM variants ${whereSql} ORDER BY CAST(id AS UNSIGNED) ASC, id ASC LIMIT ? OFFSET ?`,
    [...params, limit, offset],
  );
  return {
    rows: rows.map((r) => parse(r.payload_json)).filter(Boolean) as Row[],
    total: await count(`SELECT COUNT(*) AS total FROM variants ${whereSql}`, params),
  };
}

const RECEPTOR_PMIDS = `
  SELECT jt.pmid AS pmid, COUNT(*) AS n
    FROM bioactivities b
    JOIN JSON_TABLE(b.payload_json, '$.referencePmids[*]' COLUMNS (pmid VARCHAR(16) PATH '$')) jt
   WHERE b.receptor_id = ?
   GROUP BY jt.pmid`;

export async function listReceptorReferences(receptorId: string, limit: number, offset: number): Promise<Page> {
  const rows = await query(
    `SELECT r.payload_json, c.n FROM (${RECEPTOR_PMIDS}) c JOIN refs r ON r.pmid = c.pmid
      ORDER BY c.n DESC, r.year DESC, CAST(r.pmid AS UNSIGNED) DESC LIMIT ? OFFSET ?`,
    [receptorId, limit, offset],
  );
  return {
    rows: rows.map((r) => ({ ...(parse(r.payload_json) ?? {}), nRecords: Number(r.n) })),
    total: await count(`SELECT COUNT(*) AS total FROM (${RECEPTOR_PMIDS}) c JOIN refs r ON r.pmid = c.pmid`, [receptorId]),
  };
}

export async function getReference(pmid: string): Promise<Row | null> {
  const rows = await query("SELECT payload_json FROM refs WHERE pmid = ? LIMIT 1", [pmid]);
  return parse(rows[0]?.payload_json);
}

export async function getResidues(receptorId: string): Promise<{ scheme: string | null; residues: unknown[][] } | null> {
  const rows = await query("SELECT payload_json FROM residues WHERE receptor_id = ? LIMIT 1", [receptorId]);
  const doc = parse<Row>(rows[0]?.payload_json);
  if (!doc) return null;
  // New builds store { scheme, residues }; a bare array is accepted as well.
  if (Array.isArray(doc)) return { scheme: null, residues: doc as unknown[][] };
  return { scheme: doc.scheme ?? null, residues: Array.isArray(doc.residues) ? doc.residues : [] };
}

/* ---------------------------- compounds ---------------------------- */

export interface CompoundFilters {
  q?: string; approved?: boolean; inchikey?: string; chembl?: string; pubchem?: number; gtopdb?: number;
}

export async function listCompounds(f: CompoundFilters, limit: number, offset: number): Promise<Page> {
  const where: string[] = [];
  const params: unknown[] = [];
  const inArray = (path: string, value: number) => {
    // Ids are stored as JSON numbers or strings depending on the source stage; match either.
    where.push(`(JSON_CONTAINS(JSON_EXTRACT(payload_json, '${path}'), ?) OR JSON_CONTAINS(JSON_EXTRACT(payload_json, '${path}'), JSON_QUOTE(?)))`);
    params.push(String(value), String(value));
  };
  if (f.q !== undefined) { where.push("name LIKE ?"); params.push(`%${likeEscape(f.q)}%`); }
  if (f.approved !== undefined) { where.push("is_approved_drug = ?"); params.push(f.approved ? 1 : 0); }
  if (f.inchikey !== undefined) { where.push("JSON_VALUE(payload_json, '$.inchiKey') = ?"); params.push(f.inchikey.toUpperCase()); }
  if (f.chembl !== undefined) {
    where.push("JSON_CONTAINS(JSON_EXTRACT(payload_json, '$.chemblIds'), JSON_QUOTE(?))");
    params.push(f.chembl.toUpperCase());
  }
  if (f.pubchem !== undefined) inArray("$.pubchemCids", f.pubchem);
  if (f.gtopdb !== undefined) inArray("$.gtopdbIds", f.gtopdb);
  const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = await query(
    `SELECT payload_json FROM ligands ${whereSql} ORDER BY id ASC LIMIT ? OFFSET ?`,
    [...params, limit, offset],
  );
  return {
    rows: rows.map((r) => parse(r.payload_json)).filter(Boolean) as Row[],
    total: await count(`SELECT COUNT(*) AS total FROM ligands ${whereSql}`, params),
  };
}

export async function getCompound(id: string): Promise<Row | null> {
  const rows = await query("SELECT payload_json FROM ligands WHERE id = ? LIMIT 1", [id]);
  return parse(rows[0]?.payload_json);
}

export async function compoundReceptors(id: string): Promise<Row[]> {
  const rows = await query(
    `SELECT r.id AS receptorId, r.gene, r.name, r.uniprot, c.n AS nRecords, c.maxP AS maxPValue
       FROM (SELECT receptor_id, COUNT(*) AS n, MAX(p_value) AS maxP FROM bioactivities
              WHERE ligand_id = ? GROUP BY receptor_id) c
       JOIN receptors r ON r.id = c.receptor_id
      ORDER BY r.gene ASC, r.id ASC`,
    [id],
  );
  return rows.map((r) => ({ ...r, nRecords: Number(r.nRecords), maxPValue: r.maxPValue == null ? null : Number(r.maxPValue) }));
}

/* ------------------ values read for the documentation ------------------ */

const DOCS_TTL_MS = 10 * 60_000;
const docsCache: Record<string, { at: number; release: string | null; value: any }> = ((globalThis as any).__helix7DocsCache ??= {});

/** Values shown on the documentation page are re-read when the release changes or after ten minutes. */
async function cachedForDocs<T>(key: string, load: () => Promise<T>): Promise<T> {
  const release = await releaseId();
  const hit = docsCache[key];
  if (hit && hit.release === release && Date.now() - hit.at < DOCS_TTL_MS) return hit.value as T;
  const value = await load();
  docsCache[key] = { at: Date.now(), release, value };
  return value;
}

export const exampleIds = () => cachedForDocs("examples", loadExampleIds);
export const filterVocabulary = () => cachedForDocs("vocabulary", loadFilterVocabulary);

/** Real identifiers for the documentation examples; null where the database has none. */
async function loadExampleIds(): Promise<{ compound: string | null; pmid: string | null }> {
  const one = async (sql: string) => {
    try { const [rows] = await sqlPool.execute(sql); return (rows as Row[])[0]?.v != null ? String((rows as Row[])[0].v) : null; }
    catch { return null; }
  };
  return {
    compound: await one("SELECT id AS v FROM ligands WHERE is_approved_drug = 1 ORDER BY id ASC LIMIT 1"),
    pmid: await one("SELECT pmid AS v FROM refs ORDER BY CAST(pmid AS UNSIGNED) ASC LIMIT 1"),
  };
}

/** Distinct values of the exact-match filters in the loaded release; null where a query fails. */
async function loadFilterVocabulary(): Promise<Record<string, string[] | null>> {
  const values = async (sql: string) => {
    try { const [rows] = await sqlPool.execute(sql); return (rows as Row[]).map((r) => String(r.v)); }
    catch { return null; }
  };
  // One pass over the records table for its three columns.
  let combos: Row[] | null = null;
  try { combos = (await sqlPool.execute("SELECT assay_type, action, source FROM bioactivities GROUP BY assay_type, action, source"))[0] as Row[]; }
  catch { combos = null; }
  const distinct = (key: string) =>
    combos === null ? null : [...new Set(combos.map((r) => r[key]).filter((v) => v !== null && v !== ""))].map(String).sort((a, b) => a.localeCompare(b));
  return {
    class: await values("SELECT DISTINCT class_code AS v FROM receptors WHERE class_code <> '' ORDER BY v"),
    tdl: await values("SELECT DISTINCT dev_tdl AS v FROM receptors WHERE dev_tdl IS NOT NULL ORDER BY v"),
    assay_type: distinct("assay_type"),
    action: distinct("action"),
    source: distinct("source"),
    significance: await values("SELECT DISTINCT significance AS v FROM variants WHERE significance IS NOT NULL ORDER BY v"),
  };
}
