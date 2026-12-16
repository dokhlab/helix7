import { methodNotAllowed, preflight, serve } from "@/lib/api/serve";

export const dynamic = "force-dynamic";

/** Public REST API. Every endpoint is declared in src/lib/api/registry.ts. */
export async function GET(req: Request, { params }: { params: Promise<{ path?: string[] }> }) {
  return serve(req, (await params).path ?? []);
}

export const OPTIONS = preflight;
export const POST = methodNotAllowed;
export const PUT = methodNotAllowed;
export const PATCH = methodNotAllowed;
export const DELETE = methodNotAllowed;
