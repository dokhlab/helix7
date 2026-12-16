/** Request dispatcher of /api/v1: rate limit, routing, validation, formatting. */
import "server-only";
import { RATE_LIMIT_BURST } from "./config";
import { releaseId } from "./db";
import { project, toTsv } from "./fields";
import { handlerFor } from "./handlers";
import { ApiError, baseHeaders, errorResponse, jsonResponse, parseParams, tsvResponse, wantsTsv } from "./http";
import { clientKey, takeToken } from "./ratelimit";
import { matchEndpoint } from "./registry";

/** Scheme and host as the client addressed them (behind the reverse proxy). */
export function requestOrigin(req: Request): string {
  const url = new URL(req.url);
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? url.host;
  const proto = (req.headers.get("x-forwarded-proto") ?? url.protocol.replace(":", "")).split(",")[0].trim();
  return `${proto}://${host}`;
}

export async function serve(req: Request, segments: string[]): Promise<Response> {
  const rate = takeToken(clientKey(req.headers));
  const rateHeaders = { "X-RateLimit-Limit": String(RATE_LIMIT_BURST), "X-RateLimit-Remaining": String(rate.remaining) };
  if (!rate.allowed) {
    return errorResponse(
      new ApiError(429, "rate_limited", `rate limit exceeded; retry in ${rate.retryAfter} s`, { "Retry-After": String(rate.retryAfter) }),
      baseHeaders(null, rateHeaders),
    );
  }
  const release = await releaseId();
  const headers = () => baseHeaders(release, rateHeaders);
  try {
    const match = matchEndpoint(segments);
    if (!match) throw new ApiError(404, "not_found", `no endpoint at /api/v1/${segments.map(encodeURIComponent).join("/")}; the list is at /api/v1`);
    const { endpoint, pathParams } = match;
    const url = new URL(req.url);
    const params = parseParams(endpoint, pathParams, url.searchParams);
    const result = await handlerFor(endpoint)({ params, origin: requestOrigin(req) });
    const fields = endpoint.fields[0]?.fields ?? [];
    const shape = (row: Record<string, any>) => (fields.length ? project(fields, row) : row);

    if (result.kind === "raw") return jsonResponse(result.body, 200, headers());
    if (result.kind === "object") return jsonResponse({ release, data: shape(result.data) }, 200, headers());

    const limit = params.limit as number;
    const offset = params.offset as number;
    if (wantsTsv(endpoint, url.searchParams, req.headers.get("accept"))) {
      const h = headers();
      h.set("X-Total-Count", String(result.total));
      h.set("X-Limit", String(limit));
      h.set("X-Offset", String(offset));
      return tsvResponse(toTsv(fields, result.rows), h, `helix7-${endpoint.id}.tsv`);
    }
    return jsonResponse({ release, total: result.total, limit, offset, data: result.rows.map(shape) }, 200, headers());
  } catch (err) {
    if (err instanceof ApiError) return errorResponse(err, headers());
    console.error("[api] unexpected error:", err);
    return errorResponse(new ApiError(500, "internal_error", "the request could not be completed"), headers());
  }
}

export function methodNotAllowed(): Response {
  return errorResponse(
    new ApiError(405, "method_not_allowed", "this API is read-only; use GET", { Allow: "GET, HEAD, OPTIONS" }),
    baseHeaders(null),
  );
}

export function preflight(): Response {
  const h = baseHeaders(null);
  h.set("Access-Control-Allow-Headers", "Accept, Content-Type");
  h.set("Access-Control-Max-Age", "86400");
  return new Response(null, { status: 204, headers: h });
}
