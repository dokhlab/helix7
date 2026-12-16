#!/usr/bin/env node
/**
 * Smoke test of the public API, the download routes and the pages that go with them.
 *
 *   node scripts/api-smoke.mjs            (inside the app container; BASE defaults to http://127.0.0.1:3000)
 *
 * Reads the endpoint list from /api/v1, so an endpoint added to the registry is tested without editing
 * this file. Compares totals with direct SELECT COUNT(*) on the database named by DBHOST, DBPORT,
 * HELIX7_DBNAME, HELIX7_DBUSER, HELIX7_DBPASS (read-only statements). Exit status 1 when a check fails.
 *
 * The app keys its rate limit on the last X-Forwarded-For entry. The test sends that header itself, one
 * address per group of requests, so it must talk to the app directly, not through a proxy that rewrites it.
 */
import crypto from "node:crypto";
import http from "node:http";
import mysql from "mysql2/promise";

const BASE = (process.env.BASE ?? "http://127.0.0.1:3000").replace(/\/+$/, "");
const base = new URL(BASE);
let passed = 0;
const failures = [];
let ipCounter = 0;
let ip = "198.51.100.1";
const nextIp = () => { ipCounter += 1; ip = `198.51.100.${(ipCounter % 250) + 1}`; requestsOnIp = 0; };
let requestsOnIp = 0;

function check(name, ok, detail = "") {
  if (ok) { passed += 1; console.log(`PASS  ${name}`); }
  else { failures.push(name); console.log(`FAIL  ${name}${detail ? `  -- ${detail}` : ""}`); }
}
function info(text) { console.log(`      ${text}`); }

/** Raw request: the path is sent exactly as given (fetch would normalize ".." away). */
function raw(path, { method = "GET", headers = {}, from } = {}) {
  if (!from) { requestsOnIp += 1; if (requestsOnIp > 40) nextIp(); }
  return new Promise((resolve, reject) => {
    const req = http.request(
      { host: base.hostname, port: base.port || 80, method, path, headers: { "X-Forwarded-For": from ?? ip, ...headers } },
      (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () => resolve({ status: res.statusCode, headers: res.headers, buffer: Buffer.concat(chunks) }));
      },
    );
    req.on("error", reject);
    req.setTimeout(120000, () => req.destroy(new Error(`timeout: ${path}`)));
    req.end();
  });
}
async function get(path, opts) {
  const r = await raw(path, opts);
  r.text = r.buffer.toString("utf8");
  try { r.json = JSON.parse(r.text); } catch { r.json = null; }
  return r;
}
const isError = (r, status, code) =>
  r.status === status && r.json?.error && typeof r.json.error.message === "string" && (!code || r.json.error.code === code);
const withQuery = (path, extra) => `${path}${path.includes("?") ? "&" : "?"}${extra}`;

const db = await mysql.createConnection({
  host: process.env.DBHOST, port: Number(process.env.DBPORT ?? 3306), user: process.env.HELIX7_DBUSER,
  password: process.env.HELIX7_DBPASS, database: process.env.HELIX7_DBNAME ?? "helix7",
});
const scalar = async (sql, params = []) => Object.values((await db.execute(sql, params))[0][0] ?? { v: null })[0];

console.log(`# Helix7 API smoke test  ${new Date().toISOString()}`);
console.log(`# app ${BASE}   database ${process.env.DBHOST}/${process.env.HELIX7_DBNAME}`);

/* ---------------------------------------------------------------- index */
console.log("\n## index, release, redirect");
const redirect = await get("/api");
check("/api redirects to /api/v1", [301, 302, 307, 308].includes(redirect.status) && redirect.headers.location === "/api/v1",
  `status ${redirect.status}, location ${redirect.headers.location}`);

const index = await get("/api/v1");
check("/api/v1 returns 200 with { release, data }", index.status === 200 && index.json && "release" in index.json && index.json.data);
const endpoints = index.json?.data?.endpoints ?? [];
const RELEASE = index.json?.release ?? null;
const dbManifest = JSON.parse((await scalar("SELECT payload_json FROM singleton_json WHERE id = 'manifest'")) ?? "null");
info(`release reported by the API: ${RELEASE}; release in the database manifest: ${dbManifest?.release?.id}`);
check("release id is a non-empty string and equals the database manifest", typeof RELEASE === "string" && RELEASE !== "" && RELEASE === dbManifest?.release?.id);
check("index lists endpoints", endpoints.length >= 17, `${endpoints.length} endpoints`);
check("index carries the upstream versions of the manifest",
  JSON.stringify(index.json?.data?.sources) === JSON.stringify(dbManifest?.sources));
const rateLimit = index.json?.data?.rateLimit ?? {};
const MAX_LIMIT = index.json?.data?.pagination?.maxLimit;
const DEFAULT_LIMIT = index.json?.data?.pagination?.defaultLimit;
info(`rate limit reported: ${rateLimit.requestsPerMinute}/min, burst ${rateLimit.burst}; limit default ${DEFAULT_LIMIT}, max ${MAX_LIMIT}`);

const rel = await get("/api/v1/release");
check("/api/v1/release returns release, sources, counts equal to the database manifest",
  rel.status === 200 && JSON.stringify(rel.json.data.release) === JSON.stringify(dbManifest.release)
  && JSON.stringify(rel.json.data.sources) === JSON.stringify(dbManifest.sources)
  && JSON.stringify(rel.json.data.counts) === JSON.stringify(dbManifest.counts));

/* ------------------------------------------------- every endpoint, example */
console.log("\n## every endpoint: example request, envelope, headers");
const firstCompound = (await get("/api/v1/compounds?limit=1")).json?.data?.[0]?._id;
const somePmid = await scalar("SELECT pmid FROM refs ORDER BY CAST(pmid AS UNSIGNED) LIMIT 1");
const fill = (p) => p.replace("{compound-id}", encodeURIComponent(firstCompound ?? "")).replace("{pmid}", somePmid ?? "");
const lists = [];
for (const e of endpoints) {
  const path = fill(e.example);
  const r = await get(path);
  const cors = r.headers["access-control-allow-origin"] === "*";
  const header = r.headers["x-helix7-release"] === RELEASE;
  if (e.kind === "list") {
    const j = r.json ?? {};
    const ok = r.status === 200 && j.release === RELEASE && Number.isInteger(j.total) && Number.isInteger(j.limit)
      && Number.isInteger(j.offset) && Array.isArray(j.data) && j.data.length <= j.limit && j.data.length <= j.total;
    check(`${path} -> 200, list envelope, CORS, release header`, ok && cors && header, `status ${r.status}`);
    info(`total ${j.total}, returned ${j.data?.length}`);
    lists.push({ ...e, path, total: j.total });
  } else if (e.kind === "object") {
    check(`${path} -> 200, { release, data }, CORS, release header`,
      r.status === 200 && r.json?.release === RELEASE && r.json.data && typeof r.json.data === "object" && cors && header, `status ${r.status}`);
  } else {
    check(`${path} -> 200 JSON document, CORS, release header`, r.status === 200 && r.json && cors && header, `status ${r.status}`);
  }
}
const variantsLoaded = Number(await scalar("SELECT COUNT(*) FROM variants")) > 0;
const skipped = [];
function skip(name, why) { skipped.push(name); console.log(`SKIP  ${name}  -- ${why}`); }
if (!variantsLoaded) skip("variants endpoint against data", "the variants table is empty in this database; only the empty-list behavior is exercised");
const mustHaveItems = lists.filter((l) => variantsLoaded || !l.path.includes("/variants"));
check("every example of a list returns at least one item (the examples are real)",
  mustHaveItems.every((l) => l.total > 0), mustHaveItems.filter((l) => !(l.total > 0)).map((l) => l.path).join(", "));

/* ------------------------------------------------------------ pagination */
console.log("\n## pagination bounds and paging consistency (every list endpoint)");
for (const l of lists) {
  nextIp();
  const p = l.path.replace(/([?&])limit=\d+&?/, "$1").replace(/[?&]$/, "");
  const noLimit = await get(p);
  const one = await get(withQuery(p, "limit=1"));
  const tooMany = await get(withQuery(p, `limit=${MAX_LIMIT + 1}`));
  const max = await get(withQuery(p, `limit=${MAX_LIMIT}`));
  const zero = await get(withQuery(p, "limit=0"));
  const neg = await get(withQuery(p, "offset=-1"));
  const text = await get(withQuery(p, "limit=abc"));
  const past = await get(withQuery(p, `offset=${l.total}`));
  const two = await get(withQuery(p, "limit=2"));
  const second = await get(withQuery(p, "limit=1&offset=1"));
  const unknown = await get(withQuery(p, "nosuchparam=1"));
  const twice = await get(withQuery(p, "limit=1&limit=2"));
  const ok = noLimit.json?.limit === DEFAULT_LIMIT && noLimit.json?.data.length === Math.min(DEFAULT_LIMIT, l.total)
    && one.json?.data.length === Math.min(1, l.total) && one.json?.limit === 1
    && isError(tooMany, 400, "invalid_parameter") && max.status === 200 && max.json.data.length === Math.min(MAX_LIMIT, l.total)
    && isError(zero, 400, "invalid_parameter") && isError(neg, 400, "invalid_parameter") && isError(text, 400, "invalid_parameter")
    && past.status === 200 && past.json.data.length === 0 && past.json.total === l.total
    && (l.total < 2 || JSON.stringify(two.json.data[1]) === JSON.stringify(second.json.data[0]))
    && isError(unknown, 400, "unknown_parameter") && isError(twice, 400, "invalid_parameter");
  check(`${p}: default ${DEFAULT_LIMIT}, limit=1, limit=${MAX_LIMIT} ok; limit=${MAX_LIMIT + 1}, 0, abc, offset=-1, unknown and repeated parameter -> 400; offset=total -> empty; page 2 item = item 2`, ok,
    `statuses ${[noLimit, one, tooMany, max, zero, neg, text, past, two, second, unknown, twice].map((r) => r.status).join(",")}`);
}

/* ------------------------------------------------------------------- TSV */
console.log("\n## TSV output");
for (const l of lists) {
  nextIp();
  const j = await get(l.path);
  const t = await get(withQuery(l.path, "format=tsv"));
  if (!l.tsv) {
    check(`${l.path}: format=tsv is refused (endpoint is JSON only)`, isError(t, 400, "invalid_parameter"), `status ${t.status}`);
    continue;
  }
  const a = await get(l.path, { headers: { Accept: "text/tab-separated-values" } });
  const lines = t.text.replace(/\n$/, "").split("\n");
  const width = lines[0].split("\t").length;
  const ok = t.status === 200 && String(t.headers["content-type"]).startsWith("text/tab-separated-values")
    && lines.length - 1 === j.json.data.length && lines.every((x) => x.split("\t").length === width) && width > 1
    && Number(t.headers["x-total-count"]) === j.json.total && t.headers["x-helix7-release"] === RELEASE
    && a.text === t.text && String(a.headers["content-type"]).startsWith("text/tab-separated-values");
  check(`${l.path}: TSV has a header and ${j.json.data.length} rows of ${width} columns, X-Total-Count = JSON total, Accept header gives the same`, ok, `status ${t.status}`);
}
const objTsv = await get("/api/v1/receptors/DRD2?format=tsv");
check("format=tsv on a single-object endpoint -> 400", isError(objTsv, 400, "invalid_parameter"), `status ${objTsv.status}`);
const badFormat = await get("/api/v1/receptors?format=xml");
check("format=xml -> 400", isError(badFormat, 400, "invalid_parameter"), `status ${badFormat.status}`);

/* ----------------------------------------------------------- identifiers */
console.log("\n## identifiers, 404 and 400");
nextIp();
const forms = [];
for (const id of ["drd2_human", "DRD2_HUMAN", "DRD2", "drd2", "P14416", "p14416"]) forms.push((await get(`/api/v1/receptors/${id}`)).json?.data?._id);
check("receptor id, gene symbol and UniProt accession resolve to drd2_human in any letter case", forms.every((x) => x === "drd2_human"), forms.join(","));
const stored = JSON.parse(await scalar("SELECT payload_json FROM receptors WHERE id = 'drd2_human'"));
const full = (await get("/api/v1/receptors/DRD2")).json?.data;
check("/receptors/DRD2 returns the stored document unchanged", JSON.stringify(full) === JSON.stringify(stored));
for (const path of ["/api/v1/receptors/NOT_A_RECEPTOR", "/api/v1/receptors/NOT_A_RECEPTOR/records", "/api/v1/receptors/NOT_A_RECEPTOR/structures",
  "/api/v1/receptors/NOT_A_RECEPTOR/diseases", "/api/v1/receptors/NOT_A_RECEPTOR/expression", "/api/v1/receptors/NOT_A_RECEPTOR/variants",
  "/api/v1/receptors/NOT_A_RECEPTOR/references", "/api/v1/receptors/NOT_A_RECEPTOR/residues", "/api/v1/compounds/not-a-compound",
  "/api/v1/references/999999999", "/api/v1/nosuchendpoint", "/api/v1/receptors/DRD2/nosuch", "/api/v1/receptors/DRD2/records/extra"]) {
  const r = await get(path);
  check(`${path} -> 404 not_found`, isError(r, 404, "not_found"), `status ${r.status}`);
}
nextIp();
for (const path of ["/api/v1/receptors?olfactory=maybe", "/api/v1/receptors?q=", "/api/v1/compounds?approved=2", "/api/v1/compounds?inchikey=notakey",
  "/api/v1/compounds?chembl=54", "/api/v1/compounds?pubchem=abc", "/api/v1/compounds?gtopdb=0", "/api/v1/records?pmid=abc",
  "/api/v1/records?min_p=high", "/api/v1/records?min_p=9&max_p=5", "/api/v1/records?receptor=NOT_A_RECEPTOR", "/api/v1/references/12abc",
  "/api/v1/receptors/DRD2/records?approved=yes", `/api/v1/receptors?q=${"a".repeat(201)}`, "/api/v1/receptors/DRD2?limit=5"]) {
  const r = await get(path);
  check(`${path.slice(0, 70)} -> 400`, r.status === 400 && r.json?.error?.code && r.json.error.message, `status ${r.status}`);
}
const inj = await get(`/api/v1/receptors?q=${encodeURIComponent("' OR '1'='1")}`);
check("a quote in q is data, not SQL: 200 with total 0", inj.status === 200 && inj.json.total === 0, `status ${inj.status}, total ${inj.json?.total}`);
const pct = await get("/api/v1/compounds?q=%25&limit=1");
const pctDb = Number(await scalar("SELECT COUNT(*) FROM ligands WHERE name LIKE '%\\\\%%'"));
check("q=% matches names containing a percent sign only (LIKE wildcards escaped)", pct.status === 200 && pct.json.total === pctDb, `api ${pct.json?.total}, db ${pctDb}`);
const e404 = await get("/api/v1/receptors/NOT_A_RECEPTOR");
const e400 = await get("/api/v1/receptors?limit=0");
check("error responses (404, 400) carry the release header and CORS",
  e404.headers["x-helix7-release"] === RELEASE && e400.headers["x-helix7-release"] === RELEASE && e404.headers["access-control-allow-origin"] === "*");
const post = await get("/api/v1/receptors", { method: "POST" });
check("POST -> 405 with Allow header and error shape", isError(post, 405, "method_not_allowed") && /GET/.test(post.headers.allow ?? ""), `status ${post.status}`);
const options = await get("/api/v1/receptors", { method: "OPTIONS" });
check("OPTIONS -> 204 with CORS headers", options.status === 204 && options.headers["access-control-allow-origin"] === "*", `status ${options.status}`);
const head = await get("/api/v1/receptors?limit=1", { method: "HEAD" });
check("HEAD -> 200 without a body", head.status === 200 && head.buffer.length === 0, `status ${head.status}`);

/* ------------------------------------------------ totals against the database */
console.log("\n## totals against direct SELECT COUNT(*)");
nextIp();
async function total(path, sql, params = []) {
  const api = (await get(path)).json?.total;
  const direct = Number(await scalar(sql, params));
  check(`${path}: total ${api} = COUNT(*) ${direct}`, api === direct && Number.isInteger(api));
  return api;
}
const vocab = async (sql) => (await db.execute(sql))[0].map((r) => Object.values(r)[0]);
await total("/api/v1/receptors", "SELECT COUNT(*) FROM receptors");
await total("/api/v1/compounds", "SELECT COUNT(*) FROM ligands");
await total("/api/v1/records", "SELECT COUNT(*) FROM bioactivities");
const drd2 = await total("/api/v1/receptors/DRD2/records", "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human'");
check("DRD2 has records (the equality above is not 0 = 0)", drd2 > 0, `total ${drd2}`);
await total("/api/v1/records?receptor=P14416", "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human'");
await total("/api/v1/receptors?olfactory=true", "SELECT COUNT(*) FROM receptors WHERE is_olfactory = 1");
await total("/api/v1/receptors?olfactory=false&orphan=true", "SELECT COUNT(*) FROM receptors WHERE is_olfactory = 0 AND is_orphan = 1");
for (const c of (await vocab("SELECT DISTINCT class_code FROM receptors ORDER BY 1")).slice(0, 3))
  await total(`/api/v1/receptors?class=${encodeURIComponent(c)}`, "SELECT COUNT(*) FROM receptors WHERE class_code = ?", [c]);
for (const t of await vocab("SELECT DISTINCT dev_tdl FROM receptors WHERE dev_tdl IS NOT NULL ORDER BY 1"))
  await total(`/api/v1/receptors?tdl=${encodeURIComponent(t)}`, "SELECT COUNT(*) FROM receptors WHERE dev_tdl = ?", [t]);
const fam = await scalar("SELECT family FROM receptors WHERE id = 'drd2_human'");
await total(`/api/v1/receptors?family=${encodeURIComponent(fam)}`, "SELECT COUNT(*) FROM receptors WHERE family = ?", [fam]);
await total("/api/v1/compounds?approved=true", "SELECT COUNT(*) FROM ligands WHERE is_approved_drug = 1");
for (const a of await vocab("SELECT DISTINCT assay_type FROM bioactivities WHERE receptor_id = 'drd2_human' AND assay_type IS NOT NULL ORDER BY 1"))
  await total(`/api/v1/receptors/DRD2/records?assay_type=${encodeURIComponent(a)}`, "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND assay_type = ?", [a]);
for (const a of (await vocab("SELECT DISTINCT action FROM bioactivities WHERE receptor_id = 'drd2_human' AND action IS NOT NULL ORDER BY 1")).slice(0, 4))
  await total(`/api/v1/receptors/DRD2/records?action=${encodeURIComponent(a)}`, "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND action = ?", [a]);
for (const s of await vocab("SELECT DISTINCT source FROM bioactivities WHERE source IS NOT NULL ORDER BY 1"))
  await total(`/api/v1/receptors/DRD2/records?source=${encodeURIComponent(s)}`, "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND source = ?", [s]);
await total("/api/v1/receptors/DRD2/records?approved=true", "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND is_approved_drug = 1");
await total("/api/v1/receptors/DRD2/records?default_view=true", "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND default_view = 1");
await total("/api/v1/records?default_view=false", "SELECT COUNT(*) FROM bioactivities WHERE default_view = 0");
await total("/api/v1/receptors/DRD2/records?min_p=8&max_p=9", "SELECT COUNT(*) FROM bioactivities WHERE receptor_id = 'drd2_human' AND p_value >= 8 AND p_value <= 9");
await total("/api/v1/receptors/DRD2/variants", "SELECT COUNT(*) FROM variants WHERE receptor_id = 'drd2_human'");
for (const s of await vocab("SELECT DISTINCT significance FROM variants WHERE receptor_id = 'drd2_human' AND significance IS NOT NULL ORDER BY 1"))
  await total(`/api/v1/receptors/DRD2/variants?significance=${encodeURIComponent(s)}`, "SELECT COUNT(*) FROM variants WHERE receptor_id = 'drd2_human' AND significance = ?", [s]);
nextIp();

// Filters checked on the returned items, and against the stored document.
const strong = (await get(`/api/v1/receptors/DRD2/records?min_p=9&approved=true&limit=${MAX_LIMIT}`)).json;
check("min_p=9&approved=true: every returned record has pValue >= 9 and isApprovedDrug",
  strong.data.length > 0 && strong.data.every((r) => r.pValue >= 9 && r.isApprovedDrug === true), `${strong.data.length} records`);
const ordered = (await get(`/api/v1/receptors/DRD2/records?limit=${MAX_LIMIT}`)).json.data.map((r) => r.pValue);
check("records of one receptor are ordered by p value, highest first, records without a value last",
  ordered.every((v, i) => i === 0 || (ordered[i - 1] !== null && (v === null || ordered[i - 1] >= v)) || (ordered[i - 1] === null && v === null)));
check("DRD2 has records without a p value, so 'last' is exercised", ordered.includes(null) || drd2 > MAX_LIMIT, "no null within the first page; see the SQL count");
const globalIds = (await get("/api/v1/records?limit=200")).json.data.map((r) => r._id);
check("/records without receptor is ordered by record id", globalIds.length === 200 && globalIds.every((v, i) => i === 0 || globalIds[i - 1] < v));
const cmp = strong.data[0].ligandId;
await total(`/api/v1/records?compound=${encodeURIComponent(cmp)}`, "SELECT COUNT(*) FROM bioactivities WHERE ligand_id = ?", [cmp]);
const compound = (await get(`/api/v1/compounds/${encodeURIComponent(cmp)}`)).json?.data;
const nRec = Number(await scalar("SELECT COUNT(DISTINCT receptor_id) FROM bioactivities WHERE ligand_id = ?", [cmp]));
check(`/compounds/${cmp}: lists ${nRec} receptors, DRD2 among them, record counts sum to the compound's records`,
  compound?._id === cmp && compound.receptors.length === nRec && compound.receptors.some((r) => r.receptorId === "drd2_human")
  && compound.receptors.reduce((s, r) => s + r.nRecords, 0) === Number(await scalar("SELECT COUNT(*) FROM bioactivities WHERE ligand_id = ?", [cmp])));
for (const [param, key] of [["inchikey", "inchiKey"], ["chembl", "chemblIds"], ["pubchem", "pubchemCids"], ["gtopdb", "gtopdbIds"]]) {
  const row = await scalar(`SELECT payload_json FROM ligands WHERE JSON_LENGTH(JSON_EXTRACT(payload_json, '$.${key}')) > 0 OR JSON_TYPE(JSON_EXTRACT(payload_json, '$.${key}')) = 'STRING' ORDER BY id LIMIT 1`);
  if (!row) { check(`compounds?${param}=: a stored compound has ${key}`, false, "no stored compound carries the identifier"); continue; }
  const doc = JSON.parse(row);
  const value = Array.isArray(doc[key]) ? doc[key][0] : doc[key];
  const r = (await get(`/api/v1/compounds?${param}=${encodeURIComponent(value)}`)).json;
  const has = (d) => (Array.isArray(d[key]) ? d[key].map(String).includes(String(value)) : String(d[key]) === String(value));
  check(`/compounds?${param}=${value}: finds ${doc._id}; every hit carries the identifier`, r?.total >= 1 && r.data.some((d) => d._id === doc._id) && r.data.every(has), `total ${r?.total}`);
}
const lower = (await get("/api/v1/compounds?q=HALOPERIDOL")).json.total;
const upper = (await get("/api/v1/compounds?q=haloperidol")).json.total;
check("compound name search ignores letter case and finds haloperidol", lower === upper && lower > 0, `${lower} vs ${upper}`);
const caseA = (await get("/api/v1/receptors/DRD2/records?source=chembl")).json.total;
const caseB = (await get("/api/v1/receptors/DRD2/records?source=ChEMBL")).json.total;
check("exact-match filters ignore letter case (source=chembl = source=ChEMBL, non-zero)", caseA === caseB && caseA > 0, `${caseA} vs ${caseB}`);

const refs = (await get(`/api/v1/receptors/DRD2/references?limit=${MAX_LIMIT}`)).json;
check(`DRD2 references: total ${refs.total} = referenceCount ${stored.referenceCount} of the stored document`, refs.total === stored.referenceCount && refs.total > 0);
check("DRD2 references: the first items equal keyReferences of the stored document (same ranking rule)",
  JSON.stringify(refs.data.slice(0, 10).map((r) => [r.pmid, r.nRecords])) === JSON.stringify((stored.keyReferences ?? []).slice(0, 10).map((r) => [r.pmid, r.nRecords])));
const pm = refs.data[0].pmid;
const byPmid = (await get(`/api/v1/records?pmid=${pm}&receptor=DRD2&limit=${MAX_LIMIT}`)).json;
check(`/records?pmid=${pm}&receptor=DRD2: total ${byPmid.total} = nRecords ${refs.data[0].nRecords}; every record cites it`,
  byPmid.total === refs.data[0].nRecords && byPmid.data.every((r) => r.referencePmids.includes(pm)));
const oneRef = (await get(`/api/v1/references/${pm}`)).json?.data;
check(`/references/${pm} equals the stored reference`, oneRef?.pmid === pm && oneRef.title === JSON.parse(await scalar("SELECT payload_json FROM refs WHERE pmid = ?", [pm])).title);
const structures = (await get(`/api/v1/receptors/DRD2/structures?limit=${MAX_LIMIT}`)).json;
check("DRD2 structures: total = structures + otherPdbEntries of the stored document; GPCRdb entries = structureCount",
  structures.total === (stored.structures ?? []).length + (stored.otherPdbEntries ?? []).length
  && structures.data.filter((s) => s.curatedBy === "GPCRdb").length === stored.structureCount && structures.total > 0, `total ${structures.total}`);
// A receptor with consensus constructs: they are listed, labeled, and left out of the count.
const or = JSON.parse(await scalar("SELECT payload_json FROM receptors WHERE gene = ?", ["OR6C76"]));
const orS = (await get(`/api/v1/receptors/OR6C76/structures?limit=${MAX_LIMIT}`)).json;
const consensus = orS.data.filter((s) => s.curatedBy === "GPCRdb, consensus construct (not counted)");
check("OR6C76 structures: consensus constructs are labeled and not counted",
  consensus.length === (or.engineeredStructureCount ?? -1) && consensus.length > 0
  && orS.data.filter((s) => s.curatedBy === "GPCRdb").length === or.structureCount
  && consensus.every((s) => s.rcsbClass === "consensus construct"), `consensus ${consensus.length}, counted ${or.structureCount}`);
// Coupling: every statement names its source record.
check("DRD2 coupling: every annotation names GtoPdb, a target id and a URL; no hand-curated source remains",
  (stored.gProteinCoupling ?? []).length > 0
  && stored.gProteinCoupling.every((c) => c.source === "GtoPdb" && c.sourceId && /^https:\/\//.test(c.sourceUrl))
  && !JSON.stringify(stored).includes("Helix7 curation"), JSON.stringify(stored.gProteinCoupling));
check("DRD2 coupling evidence: every laboratory row names its dataset and at least one paper",
  (stored.couplingEvidence ?? []).length > 0
  && stored.couplingEvidence.every((e) => e.dataset && (e.refs ?? []).some((r) => r.pmid || r.doi)), `${(stored.couplingEvidence ?? []).length} rows`);
const diseases = (await get("/api/v1/receptors/DRD2/diseases")).json;
const expression = (await get("/api/v1/receptors/DRD2/expression")).json;
check("DRD2 diseases and expression: totals = lengths of the stored lists, non-zero",
  diseases.total === stored.diseases.length && expression.total === stored.expression.length && diseases.total > 0 && expression.total > 0,
  `${diseases.total}, ${expression.total}`);
const residues = (await get(`/api/v1/receptors/DRD2/residues?limit=${MAX_LIMIT}`)).json;
check(`DRD2 residues: total ${residues.total} = sequence length ${stored.seqLength}; residues spell the stored sequence`,
  residues.total === stored.seqLength && residues.data.map((r) => r.aminoAcid).join("") === stored.sequence.slice(0, MAX_LIMIT));
check("DRD2 residues carry generic numbers", residues.data.some((r) => typeof r.genericNumber === "string" && r.genericNumber));

/* -------------------------------------- documented fields against stored keys */
console.log("\n## documented fields cover the stored documents");
nextIp();
const openapi = (await get("/api/v1/openapi.json")).json;
check("openapi.json is OpenAPI 3.1 with one path per endpoint",
  openapi?.openapi === "3.1.0" && Object.keys(openapi.paths).length === endpoints.length
  && endpoints.every((e) => openapi.paths[e.path.replace("/api/v1", "") || "/"]?.get), `${Object.keys(openapi?.paths ?? {}).length} paths`);
check("openapi.json declares every parameter the index lists",
  endpoints.every((e) => JSON.stringify(openapi.paths[e.path.replace("/api/v1", "") || "/"].get.parameters.map((p) => p.name)) === JSON.stringify(e.parameters.map((p) => p.name))));
const documented = (path) => Object.keys(openapi.paths[path].get.responses["200"].content["application/json"].schema.properties.data.items.properties);
for (const [path, table, where] of [["/records", "bioactivities", ""], ["/compounds", "ligands", ""], ["/receptors/{id}/variants", "variants", ""], ["/receptors/{id}/references", "refs", ""]]) {
  if (table === "variants" && !variantsLoaded) { skip("documented variant fields against stored documents", "the variants table is empty"); continue; }
  const [rows] = await db.execute(`SELECT payload_json FROM ${table} ${where} ORDER BY RAND(7) LIMIT 3000`);
  const keys = new Set();
  for (const r of rows) for (const k of Object.keys(JSON.parse(r.payload_json))) keys.add(k);
  const fields = new Set(documented(path));
  const missing = [...keys].filter((k) => !fields.has(k));
  const absent = [...fields].filter((k) => !keys.has(k));
  info(`${table}: stored keys not returned by the API: ${missing.join(", ") || "none"}; documented fields absent from all ${rows.length} sampled documents: ${absent.join(", ") || "none"}`);
  check(`${path}: every documented field exists in the stored ${table} documents (${rows.length} sampled)`, absent.filter((k) => k !== "nRecords").length === 0, absent.join(", "));
}

/* ------------------------------------------------- releases and downloads */
console.log("\n## release archive and downloads");
nextIp();
const releases = (await get("/api/v1/releases")).json;
check("/api/v1/releases lists at least one release with files", releases.total >= 1 && releases.data[0].files.length > 0, `total ${releases?.total}`);
check("the release served by the database is in the archive", releases.data.some((r) => r.id === RELEASE));
const current = releases.data.find((r) => r.id === RELEASE) ?? releases.data[0];
const R = current.id;
info(`release ${R}: ${current.files.length} files`);
for (const f of current.files) {
  const h = await raw(`/download/${R}/${f.file}`, { method: "HEAD" });
  check(`HEAD /download/${R}/${f.file}: 200, Content-Length ${h.headers["content-length"]} = index bytes ${f.bytes}, attachment`,
    h.status === 200 && Number(h.headers["content-length"]) === f.bytes && String(h.headers["content-disposition"]).includes(`filename="${f.file}"`)
    && String(h.headers["content-disposition"]).startsWith("attachment"));
}
const small = [...current.files].sort((a, b) => a.bytes - b.bytes).slice(0, 3);
for (const f of small) {
  const d = await raw(`/download/${R}/${f.file}`);
  const digest = crypto.createHash("sha256").update(d.buffer).digest("hex");
  const type = String(d.headers["content-type"]);
  const typeOk = f.file.endsWith(".gz") ? type === "application/gzip" && !d.headers["content-encoding"] && d.buffer[0] === 0x1f && d.buffer[1] === 0x8b
    : f.file.endsWith(".tsv") ? type.startsWith("text/tab-separated-values") : true;
  check(`GET /download/${R}/${f.file}: ${d.buffer.length} bytes, SHA-256 = index.json, Content-Type ${type}`,
    d.status === 200 && d.buffer.length === f.bytes && digest === f.sha256 && typeOk, `sha ${digest}`);
}
const first = current.files[0].file;
const traversal = [
  `/download/${R}/..%2F..%2F..%2F..%2Fetc%2Fpasswd`, `/download/${R}/%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd`,
  `/download/${R}/..%5c..%5c..%5cetc%5cpasswd`, `/download/${R}/%252e%252e%252f%252e%252e%252fetc%252fpasswd`,
  `/download/${R}/../../../../etc/passwd`, `/download/${R}/..%2F${R}%2F${first}`, `/download/${R}/.%2F${first}`,
  `/download/${R}/%2Fetc%2Fpasswd`, `/download/${R}//etc/passwd`, `/download/%2Fetc/passwd`, `/download/..%2F..%2Fetc/passwd`,
  `/download/../${R}/${first}`, `/download/..%2F${R}/${first}`, `/download/%2e%2e/${first}`, `/download/./${first}`,
  `/download/${R}/${first}%00`, `/download/${R}/${first}%00.txt`, `/download/${R}/${first}/`,
  `/download/${R}/index.json`,
  `/download/${R}/nosuchfile.tsv`, `/download/0000.00.00/${first}`, `/download/${R}/${first.toUpperCase()}x`,
];
for (const path of traversal) {
  const r = await raw(path);
  const body = r.buffer.toString("utf8");
  let verdict = (r.status === 404 || r.status === 400) && !body.includes("root:");
  let note = `status ${r.status}`;
  if ([301, 302, 307, 308].includes(r.status)) {
    // A redirect to a normalized address is acceptable only if that address is itself an allowed one.
    const to = r.headers.location ?? "";
    const follow = await raw(to.replace(/^https?:\/\/[^/]+/, ""));
    const allowed = current.files.some((f) => to.endsWith(`/download/${R}/${f.file}`));
    verdict = !follow.buffer.toString("utf8").includes("root:") && (follow.status === 404 || follow.status === 400 || (follow.status === 200 && allowed));
    note = `status ${r.status} -> ${to} -> ${follow.status}${allowed ? " (a listed file at its own address)" : ""}`;
  }
  check(`${path} is refused  [${note}]`, verdict, note);
}
// The build record and the checksums are served although index.json does not list them.
for (const name of ["manifest.json", "SHA256SUMS", "README.txt"]) {
  const r = await raw(`/download/${R}/${name}`);
  check(`/download/${R}/${name} is served (companion file)`, r.status === 200 && r.buffer.length > 0, `status ${r.status}`);
}
check("control: /etc/passwd exists in the app container, so a traversal would have had something to return",
  (await import("node:fs")).existsSync("/etc/passwd"));

/* ------------------------------------------------------------------ pages */
console.log("\n## pages");
nextIp();
const dl = await get("/download");
check("/download: 200, names the release, links every file with its SHA-256",
  dl.status === 200 && dl.text.includes(R) && current.files.every((f) => dl.text.includes(`/download/${R}/${f.file}`) && dl.text.includes(f.sha256)));
check("/download: shows every upstream source and version of index.json",
  Object.entries(current.sources).every(([name, s]) => dl.text.includes(name) && (!s.version || dl.text.includes(String(s.version).replace(/&/g, "&amp;")))),
  Object.keys(current.sources).filter((n) => !dl.text.includes(n)).join(", "));
const dlr = await get(`/download/${R}`);
check(`/download/${R}: 200 with the file list`, dlr.status === 200 && current.files.every((f) => dlr.text.includes(f.file)));
const dl404 = await get("/download/0000.00.00");
check("/download/0000.00.00 (no such release) -> 404", dl404.status === 404, `status ${dl404.status}`);
const rp = await get("/releases");
check("/releases: 200, lists every release of the archive", rp.status === 200 && releases.data.every((r) => rp.text.includes(r.id)));
const anyDoi = releases.data.some((r) => r.doi);
check(`Zenodo is mentioned on /releases and /download only when a release records a DOI (a DOI is recorded: ${anyDoi})`,
  /zenodo/i.test(rp.text) === anyDoi && /zenodo/i.test(dl.text) === Boolean(current.doi));
const docs = await get("/docs/api");
const strip = (html) => html.replace(/<!--.*?-->/g, "");
const docsText = strip(docs.text);
check("/docs/api: 200 and documents every endpoint path of the index", docs.status === 200 && endpoints.every((e) => docsText.includes(e.path)),
  endpoints.filter((e) => !docsText.includes(e.path)).map((e) => e.path).join(", "));
check("/docs/api: documents every parameter name of every endpoint",
  endpoints.every((e) => e.parameters.every((p) => docsText.includes(`>${p.name}<`))));
check("/docs/api: states the rate limit and the page-size bounds the index reports, and the release served",
  docsText.includes(`${rateLimit.requestsPerMinute} requests`) && docsText.includes(`${MAX_LIMIT}`) && docsText.includes(RELEASE)
  && docsText.includes("/api/v1/openapi.json") && docsText.includes('href="/download"'));
for (const path of ["/api/receptors?pageSize=2", "/api/search?q=drd2", "/api/tree"]) {
  const r = await get(path);
  check(`internal route ${path} still answers 200 JSON`, r.status === 200 && r.json !== null, `status ${r.status}`);
}

/* ------------------------------------------------------------- rate limit */
console.log("\n## rate limit");
const burst = rateLimit.burst;
const flood = "203.0.113.77";
const results = await Promise.all(Array.from({ length: burst + 40 }, () => get("/api/v1/nosuchendpoint", { from: flood })));
const limited = results.filter((r) => r.status === 429);
const served = results.filter((r) => r.status === 404).length;
info(`${burst + 40} concurrent requests from one address: ${served} served, ${limited.length} answered 429`);
check(`one address: about ${burst} requests are served, the rest get 429 with Retry-After and the error shape`,
  limited.length >= 30 && served >= burst && served <= burst + 10
  && limited.every((r) => isError(r, 429, "rate_limited") && Number(r.headers["retry-after"]) >= 1));
const other = await get("/api/v1", { from: "203.0.113.78" });
check("another address is not affected at the same moment", other.status === 200, `status ${other.status}`);
const page = await get("/docs/api", { from: flood });
check("the limit does not apply to pages", page.status === 200, `status ${page.status}`);

await db.end();
console.log(`\n# ${passed} passed, ${failures.length} failed, ${skipped.length} skipped`);
for (const s of skipped) console.log(`#   SKIPPED: ${s}`);
for (const f of failures) console.log(`#   FAILED: ${f}`);
process.exit(failures.length ? 1 : 0);
