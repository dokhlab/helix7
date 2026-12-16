import fs from "node:fs";
import { Readable } from "node:stream";
import { contentType, locateFile } from "@/lib/api/releases";

export const dynamic = "force-dynamic";

type Ctx = { params: Promise<{ release: string; file: string }> };

function refuse(): Response {
  return new Response(
    JSON.stringify({ error: { code: "not_found", message: "no such file in this release; the files are listed at /download" } }),
    { status: 404, headers: { "Content-Type": "application/json; charset=utf-8", "X-Content-Type-Options": "nosniff" } },
  );
}

async function respond(ctx: Ctx, withBody: boolean): Promise<Response> {
  const { release, file } = await ctx.params;
  const found = locateFile(release, file);
  if (!found) return refuse();
  const headers = {
    "Content-Type": contentType(found.file),
    "Content-Length": String(found.size),
    "Content-Disposition": `attachment; filename="${found.file.replace(/[^A-Za-z0-9._-]/g, "_")}"`,
    "Accept-Ranges": "none",
    "Cache-Control": "public, max-age=3600",
    "Access-Control-Allow-Origin": "*",
    "X-Content-Type-Options": "nosniff",
    "X-Helix7-Release": release,
  };
  if (!withBody) return new Response(null, { status: 200, headers });
  const stream = Readable.toWeb(fs.createReadStream(/* turbopackIgnore: true */ found.absolute)) as unknown as ReadableStream;
  return new Response(stream, { status: 200, headers });
}

/** Streams one file of a release. Only names listed in that release's index.json are served. */
export const GET = (_req: Request, ctx: Ctx) => respond(ctx, true);
export const HEAD = (_req: Request, ctx: Ctx) => respond(ctx, false);
