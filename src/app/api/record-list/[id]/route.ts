import { NextResponse } from "next/server";
import { getBioactivities } from "@/lib/data";

export const dynamic = "force-dynamic";

/** Every pharmacology record of one receptor (the table's "Load all"). */
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^[a-z0-9_]{2,64}$/.test(id)) {
    return NextResponse.json({ error: "bad receptor id" }, { status: 400 });
  }
  return NextResponse.json(await getBioactivities(id, true));
}
