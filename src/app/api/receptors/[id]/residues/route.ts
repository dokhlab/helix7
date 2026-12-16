import { NextResponse } from "next/server";
import { getResidues } from "@/lib/data";

export const dynamic = "force-dynamic";

/** Per-residue segment and generic-number annotation, as stored from GPCRdb. */
export async function GET(
  _req: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  try {
    const table = await getResidues(id);
    if (!table) {
      return NextResponse.json({ error: "not found" }, { status: 404 });
    }
    return NextResponse.json(table);
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 503 });
  }
}
