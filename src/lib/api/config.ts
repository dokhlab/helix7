/**
 * Constants of the public API. The documentation page and the OpenAPI
 * document read these same values, so what is documented is what is enforced.
 */
import path from "node:path";

function positiveInt(value: string | undefined, fallback: number): number {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : fallback;
}

export const API_VERSION = "v1";
export const API_BASE = `/api/${API_VERSION}`;

/** Pagination of every list endpoint. */
export const DEFAULT_LIMIT = 100;
export const MAX_LIMIT = 1000;

/**
 * Per-client rate limit (token bucket). A client may send RATE_LIMIT_BURST
 * requests at once; tokens refill at RATE_LIMIT_PER_MINUTE per minute.
 */
export const RATE_LIMIT_PER_MINUTE = positiveInt(process.env.HELIX7_API_RATE_LIMIT, 120);
export const RATE_LIMIT_BURST = positiveInt(process.env.HELIX7_API_RATE_BURST, RATE_LIMIT_PER_MINUTE);

/**
 * Header that carries the client address. The default, X-Forwarded-For, is
 * read from its LAST entry: the one appended by the reverse proxy next to the
 * application, which a client cannot forge.
 */
export const CLIENT_IP_HEADER = (process.env.HELIX7_API_CLIENT_IP_HEADER ?? "x-forwarded-for").toLowerCase();

/** Directory that holds one sub-directory per release. */
export const RELEASE_DIR = path.resolve(
  process.env.HELIX7_RELEASE_DIR || path.join(/* turbopackIgnore: true */ process.cwd(), "releases"),
);

/** Public address used in documentation examples and citation text. */
export const PUBLIC_URL = (process.env.HELIX7_PUBLIC_URL ?? "https://helix7.dokhlab.org").replace(/\/+$/, "");

export const TSV_MIME = "text/tab-separated-values";
