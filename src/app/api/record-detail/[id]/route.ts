import { NextResponse } from "next/server";
import { getBioactivity } from "@/lib/data";

export const dynamic = "force-dynamic";

/** One pharmacology record with the measurements behind it (used by the table's detail view). */
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[0-9a-f]{20}$/.test(id)) {
    return NextResponse.json({ error: "bad record id" }, { status: 400 });
  }
  const record = await getBioactivity(id);
  if (!record) return NextResponse.json({ error: "not found" }, { status: 404 });
  return NextResponse.json(record);
}
