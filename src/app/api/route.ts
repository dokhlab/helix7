import { API_BASE } from "@/lib/api/config";

export const dynamic = "force-dynamic";

/** /api -> /api/v1 (relative, so it holds behind any proxy host). */
export function GET() {
  return new Response(null, { status: 308, headers: { Location: API_BASE, "Access-Control-Allow-Origin": "*" } });
}
