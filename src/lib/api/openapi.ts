/** OpenAPI 3.1 document generated from the endpoint registry. */
import { API_BASE, RATE_LIMIT_BURST, RATE_LIMIT_PER_MINUTE, TSV_MIME } from "./config";
import type { Field, FieldType } from "./fields";
import { ENDPOINTS, type Endpoint, type Param } from "./registry";
import { HELIX7_LICENSE, LICENSES } from "../sources";

type Schema = Record<string, any>;

function typeSchema(type: FieldType): Schema {
  switch (type) {
    case "string[]": return { type: "array", items: { type: "string" } };
    case "integer[]": return { type: "array", items: { type: ["integer", "string"] } };
    case "object[]": return { type: "array", items: { type: "object" } };
    case "object": return { type: "object" };
    default: return { type };
  }
}

/** Object schema of a field list; dotted names become nested objects; every value may be null. */
function objectSchema(fields: Field[]): Schema {
  const root: Schema = { type: "object", properties: {} };
  for (const f of fields) {
    const keys = f.name.split(".");
    let cur = root;
    for (const key of keys.slice(0, -1)) cur = cur.properties[key] ??= { type: "object", properties: {} };
    const s = typeSchema(f.type);
    cur.properties[keys[keys.length - 1]] = { ...s, type: [...(Array.isArray(s.type) ? s.type : [s.type]), "null"], description: f.description };
  }
  return root;
}

function paramSchema(p: Param): Schema {
  const s: Schema = { type: p.type };
  if (p.min !== undefined) s.minimum = p.min;
  if (p.max !== undefined) s.maximum = p.max;
  if (p.default !== undefined) s.default = p.default;
  if (p.enum) s.enum = p.enum;
  if (p.pattern) s.pattern = `^(?:${p.pattern})$`;
  return s;
}

const RELEASE_ID: Schema = { type: ["string", "null"], description: "Id of the release served; null when the database holds no manifest." };
const errorRef = { content: { "application/json": { schema: { $ref: "#/components/schemas/Error" } } } };

function responses(e: Endpoint): Schema {
  const item = objectSchema(e.fields[0]?.fields ?? []);
  const note = e.fields[0]?.note;
  let schema: Schema;
  if (e.kind === "list") {
    schema = {
      type: "object", required: ["release", "total", "limit", "offset", "data"],
      properties: {
        release: RELEASE_ID,
        total: { type: "integer", description: "Items that match the request, before paging." },
        limit: { type: "integer" }, offset: { type: "integer" },
        data: { type: "array", items: item },
      },
    };
  } else if (e.kind === "object") {
    schema = { type: "object", required: ["release", "data"], properties: { release: RELEASE_ID, data: note ? { type: "object", description: note } : item } };
  } else {
    schema = { type: "object", description: note };
  }
  const content: Schema = { "application/json": { schema } };
  if (e.tsv) content[TSV_MIME] = { schema: { type: "string", description: "Header line, then one line per item." } };
  const out: Schema = {
    "200": { description: "Success.", content },
    "400": { description: "A parameter is unknown or invalid.", ...errorRef },
    "429": { description: "Rate limit exceeded; see the Retry-After header.", ...errorRef },
    "500": { description: "The query could not be completed.", ...errorRef },
    "503": { description: "The database is not reachable.", ...errorRef },
  };
  if (e.params.some((p) => p.in === "path") || e.id === "release") out["404"] = { description: "Not found.", ...errorRef };
  return out;
}

export function buildOpenApi(origin: string, release: string | null): Schema {
  const paths: Schema = {};
  for (const e of ENDPOINTS) {
    paths[e.path || "/"] = {
      get: {
        operationId: e.id,
        summary: e.summary,
        ...(e.description ? { description: e.description } : {}),
        parameters: e.params.map((p) => ({
          name: p.name, in: p.in, required: p.in === "path", description: p.description, schema: paramSchema(p),
        })),
        responses: responses(e),
      },
    };
  }
  return {
    openapi: "3.1.0",
    info: {
      title: "Helix7 API",
      version: "v1",
      summary: "Read-only access to the Helix7 database of human G protein-coupled receptors.",
      description:
        `Read-only, GET only. Rate limit: ${RATE_LIMIT_PER_MINUTE} requests per minute per client address ` +
        `(burst ${RATE_LIMIT_BURST}). Release served when this document was generated: ${release ?? "not recorded"}.`,
      license: { name: HELIX7_LICENSE, url: LICENSES[HELIX7_LICENSE].url },
    },
    servers: [{ url: `${origin}${API_BASE}` }],
    paths,
    components: {
      schemas: {
        Error: {
          type: "object", required: ["error"],
          properties: { error: { type: "object", required: ["code", "message"], properties: { code: { type: "string" }, message: { type: "string" } } } },
        },
      },
    },
  };
}
