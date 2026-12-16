/** In-memory token bucket per client address. State is per server process. */
import { CLIENT_IP_HEADER, RATE_LIMIT_BURST, RATE_LIMIT_PER_MINUTE } from "./config";

interface Bucket { tokens: number; at: number }

const store: Map<string, Bucket> =
  ((globalThis as any).__helix7RateBuckets ??= new Map<string, Bucket>());
const MAX_CLIENTS = 50_000;

export function clientKey(headers: Headers): string {
  const raw = headers.get(CLIENT_IP_HEADER);
  if (raw) {
    const parts = raw.split(",").map((s) => s.trim()).filter(Boolean);
    if (parts.length) return parts[parts.length - 1];
  }
  return headers.get("x-real-ip")?.trim() || "unknown";
}

export interface RateDecision {
  allowed: boolean;
  remaining: number;
  /** Whole seconds until one request is available again. */
  retryAfter: number;
}

export function takeToken(key: string, now = Date.now()): RateDecision {
  const perMs = RATE_LIMIT_PER_MINUTE / 60_000;
  let b = store.get(key);
  if (!b) {
    if (store.size >= MAX_CLIENTS) {
      // Forget clients whose bucket has refilled; they lose nothing.
      for (const [k, v] of store) if (v.tokens + (now - v.at) * perMs >= RATE_LIMIT_BURST) store.delete(k);
      if (store.size >= MAX_CLIENTS) store.clear();
    }
    b = { tokens: RATE_LIMIT_BURST, at: now };
    store.set(key, b);
  }
  b.tokens = Math.min(RATE_LIMIT_BURST, b.tokens + (now - b.at) * perMs);
  b.at = now;
  if (b.tokens >= 1) {
    b.tokens -= 1;
    return { allowed: true, remaining: Math.floor(b.tokens), retryAfter: 0 };
  }
  return { allowed: false, remaining: 0, retryAfter: Math.max(1, Math.ceil((1 - b.tokens) / perMs / 1000)) };
}
