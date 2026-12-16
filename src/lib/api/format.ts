/** Display helpers for the release pages. Absent values read "not recorded". */

export const NOT_RECORDED = "not recorded";

const nf = new Intl.NumberFormat("en-US");

export function formatCount(n: number | null | undefined): string {
  return typeof n === "number" && Number.isFinite(n) ? nf.format(n) : NOT_RECORDED;
}

export function formatBytes(n: number | null | undefined): string {
  if (typeof n !== "number" || !Number.isFinite(n)) return NOT_RECORDED;
  if (n < 1000) return `${n} B`;
  const units = ["kB", "MB", "GB", "TB"];
  let v = n;
  let i = -1;
  do { v /= 1000; i++; } while (v >= 1000 && i < units.length - 1);
  return `${v.toFixed(v < 10 ? 2 : 1)} ${units[i]}`;
}

/** ISO time -> "2027-01-05 14:32 UTC"; a value that is not a date is shown as stored. */
export function formatBuilt(iso: string | null | undefined): string {
  if (!iso) return NOT_RECORDED;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

export function formatDay(iso: string | null | undefined): string {
  if (!iso) return NOT_RECORDED;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toISOString().slice(0, 10);
}

export function text(value: unknown): string {
  if (value === null || value === undefined || value === "") return NOT_RECORDED;
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}
