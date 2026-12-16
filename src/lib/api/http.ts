/** Responses, errors and parameter validation of the public API. */
import { TSV_MIME } from "./config";
import type { Endpoint, Param } from "./registry";

export type ErrorCode =
  | "invalid_parameter" | "unknown_parameter" | "not_found" | "method_not_allowed"
  | "rate_limited" | "database_unavailable" | "internal_error";

export class ApiError extends Error {
  constructor(public status: number, public code: ErrorCode, message: string, public headers: Record<string, string> = {}) {
    super(message);
  }
}

export const notFound = (message: string) => new ApiError(404, "not_found", message);
export const badParam = (message: string) => new ApiError(400, "invalid_parameter", message);

export const EXPOSED_HEADERS = [
  "X-Helix7-Release", "X-Total-Count", "X-Limit", "X-Offset",
  "X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After",
];

export function baseHeaders(release: string | null, extra: Record<string, string> = {}): Headers {
  const h = new Headers({
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS",
    "Access-Control-Expose-Headers": EXPOSED_HEADERS.join(", "),
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    ...extra,
  });
  if (release) h.set("X-Helix7-Release", release);
  return h;
}

export function jsonResponse(body: unknown, status: number, headers: Headers): Response {
  headers.set("Content-Type", "application/json; charset=utf-8");
  return new Response(JSON.stringify(body), { status, headers });
}

export function tsvResponse(text: string, headers: Headers, filename: string): Response {
  headers.set("Content-Type", `${TSV_MIME}; charset=utf-8`);
  headers.set("Content-Disposition", `inline; filename="${filename}"`);
  return new Response(text, { status: 200, headers });
}

export function errorResponse(err: ApiError, headers: Headers): Response {
  for (const [k, v] of Object.entries(err.headers)) headers.set(k, v);
  return jsonResponse({ error: { code: err.code, message: err.message } }, err.status, headers);
}

export type ParamValues = Record<string, string | number | boolean | undefined>;

function parseValue(p: Param, raw: string): string | number | boolean {
  const where = `${p.in === "path" ? "path parameter" : "parameter"} '${p.name}'`;
  if (p.type === "boolean") {
    const v = raw.toLowerCase();
    if (v === "true" || v === "1") return true;
    if (v === "false" || v === "0") return false;
    throw badParam(`${where} must be true or false`);
  }
  if (p.type === "integer" || p.type === "number") {
    const ok = p.type === "integer" ? /^-?\d{1,15}$/.test(raw) : /^-?(\d+\.?\d*|\.\d+)$/.test(raw) && raw.length <= 24;
    const n = Number(raw);
    if (!ok || !Number.isFinite(n)) throw badParam(`${where} must be ${p.type === "integer" ? "an integer" : "a number"}`);
    if (p.min !== undefined && n < p.min) throw badParam(`${where} must be at least ${p.min}`);
    if (p.max !== undefined && n > p.max) throw badParam(`${where} must be at most ${p.max}`);
    return n;
  }
  if (raw === "") throw badParam(`${where} must not be empty`);
  if (raw.length > 200) throw badParam(`${where} is longer than 200 characters`);
  if (p.enum && !p.enum.includes(raw.toLowerCase())) throw badParam(`${where} must be one of: ${p.enum.join(", ")}`);
  if (p.pattern && !new RegExp(`^(?:${p.pattern})$`).test(raw)) throw badParam(`${where} is not in the expected form`);
  return p.enum ? raw.toLowerCase() : raw;
}

/** Validate path and query parameters against the endpoint's declaration. */
export function parseParams(endpoint: Endpoint, pathParams: Record<string, string>, query: URLSearchParams): ParamValues {
  const declared = new Map(endpoint.params.filter((p) => p.in === "query").map((p) => [p.name, p]));
  const seen = new Set<string>();
  const out: ParamValues = {};
  for (const [name, raw] of query) {
    const p = declared.get(name);
    if (!p) {
      throw new ApiError(400, "unknown_parameter", `unknown parameter '${name}'; this endpoint accepts: ${[...declared.keys()].join(", ")}`);
    }
    if (seen.has(name)) throw badParam(`parameter '${name}' is given more than once`);
    seen.add(name);
    out[name] = parseValue(p, raw);
  }
  for (const p of endpoint.params) {
    if (p.in === "path") out[p.name] = parseValue(p, pathParams[p.name] ?? "");
    else if (out[p.name] === undefined && p.default !== undefined) out[p.name] = p.default;
  }
  return out;
}

/** json or tsv; an explicit format parameter wins over the Accept header. */
export function wantsTsv(endpoint: Endpoint, query: URLSearchParams, accept: string | null): boolean {
  const explicit = query.get("format");
  if (explicit) return explicit.toLowerCase() === "tsv";
  return endpoint.tsv && Boolean(accept && accept.toLowerCase().includes(TSV_MIME));
}
