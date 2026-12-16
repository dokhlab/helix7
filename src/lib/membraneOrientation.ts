/**
 * Membrane normal of a GPCR structure, from residue annotation rather than
 * from the coordinate frame the file happens to be deposited in.
 *
 * The direction runs from the centroid of the intracellular ends of the
 * transmembrane helices to the centroid of their extracellular ends. Which
 * end of a helix is which is read from the segments next to it in the
 * residue table (N-term and ECLn lie outside the cell; ICLn, H8 and C-term
 * inside), never from the helix number.
 *
 * Pure functions, no DOM and no viewer: the same code runs in the browser
 * and in a Node check script.
 */
import type { ResidueRow } from "./types";

export type Side = "extracellular" | "intracellular";
export type Vec3 = [number, number, number];

/** C-alpha atoms taken from each end of a helix. */
export const END_RESIDUES = 4;
/** An end counts only when at least this many of its C-alpha atoms are in the coordinates. */
export const MIN_END_ATOMS = 2;
/** Fewer matched helices than this and no direction is reported. */
export const MIN_HELICES = 4;
/** Matched residues must carry the amino acid the table names, or the numbering does not correspond. */
export const MIN_IDENTITY = 0.8;

export function segmentSide(segment: string): Side | null {
  if (/^N-term$/i.test(segment) || /^ECL\d+$/i.test(segment)) return "extracellular";
  if (/^ICL\d+$/i.test(segment) || /^H8$/i.test(segment) || /^C-term$/i.test(segment)) return "intracellular";
  return null;
}

const opposite = (s: Side): Side => (s === "extracellular" ? "intracellular" : "extracellular");

export interface EndResidue {
  /** Sequence number in the residue table. */
  n: number;
  /** One-letter amino acid in the residue table. */
  aa: string;
}

export interface HelixEnds {
  segment: string;
  extracellular: EndResidue[];
  intracellular: EndResidue[];
}

/** Consecutive residues that share a segment name. */
export function segmentRuns(residues: ResidueRow[]): { segment: string; rows: ResidueRow[] }[] {
  const runs: { segment: string; rows: ResidueRow[] }[] = [];
  for (const row of residues) {
    const last = runs[runs.length - 1];
    if (last && last.segment === row[2]) last.rows.push(row);
    else runs.push({ segment: row[2], rows: [row] });
  }
  return runs;
}

/**
 * The residues at the two ends of every transmembrane helix whose sides can
 * be told from its neighbours. A helix whose neighbours contradict each
 * other, or say nothing, is left out.
 */
export function helixEnds(residues: ResidueRow[]): HelixEnds[] {
  const runs = segmentRuns(residues);
  const out: HelixEnds[] = [];
  runs.forEach((run, i) => {
    if (!/^TM\d+$/i.test(run.segment) || run.rows.length < 2 * END_RESIDUES) return;
    const before = i > 0 ? segmentSide(runs[i - 1].segment) : null;
    const after = i < runs.length - 1 ? segmentSide(runs[i + 1].segment) : null;
    if (!before && !after) return;
    if (before && after && before === after) return;
    const startSide = before ?? opposite(after!);
    const pick = (rows: ResidueRow[]): EndResidue[] => rows.map((r) => ({ n: r[0], aa: r[1] }));
    const start = pick(run.rows.slice(0, END_RESIDUES));
    const end = pick(run.rows.slice(-END_RESIDUES));
    out.push({
      segment: run.segment,
      extracellular: startSide === "extracellular" ? start : end,
      intracellular: startSide === "extracellular" ? end : start,
    });
  });
  return out;
}

export interface CaAtom {
  resi: number;
  /** Three-letter residue name from the coordinate file. */
  resn: string;
  x: number;
  y: number;
  z: number;
}

const THREE_TO_ONE: Record<string, string> = {
  ALA: "A", ARG: "R", ASN: "N", ASP: "D", CYS: "C", GLN: "Q", GLU: "E", GLY: "G", HIS: "H", ILE: "I",
  LEU: "L", LYS: "K", MET: "M", PHE: "F", PRO: "P", SER: "S", THR: "T", TRP: "W", TYR: "Y", VAL: "V",
};

export interface MembraneAxis {
  /** Unit vector in the coordinate frame of the file, pointing from the intracellular to the extracellular side. */
  up: Vec3;
  /** Midpoint between the two centroids. */
  center: Vec3;
  /** Distance between the two centroids, in Å. */
  span: number;
  /** Helices that contributed. */
  helices: string[];
  /** Fraction of matched end residues whose amino acid agrees with the table. */
  identity: number;
  matched: number;
}

const mean = (pts: Vec3[]): Vec3 => {
  const s: Vec3 = [0, 0, 0];
  for (const p of pts) {
    s[0] += p[0];
    s[1] += p[1];
    s[2] += p[2];
  }
  return [s[0] / pts.length, s[1] / pts.length, s[2] / pts.length];
};
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const norm = (a: Vec3) => Math.sqrt(dot(a, a));

/**
 * The membrane normal for one chain, or null when it cannot be determined:
 * fewer than MIN_HELICES helices found by residue number, the residues found
 * are not the amino acids the table names, or a helix points against the rest.
 */
export function membraneAxis(ends: HelixEnds[], atoms: CaAtom[]): MembraneAxis | null {
  const byNumber = new Map<number, CaAtom[]>();
  for (const a of atoms) {
    const list = byNumber.get(a.resi);
    if (list) list.push(a);
    else byNumber.set(a.resi, [a]);
  }
  let matched = 0;
  let identical = 0;
  const endCentroid = (residues: EndResidue[]): Vec3 | null => {
    const pts: Vec3[] = [];
    for (const r of residues) {
      const found = byNumber.get(r.n);
      if (!found) continue;
      matched += 1;
      if (THREE_TO_ONE[found[0].resn.toUpperCase()] === r.aa.toUpperCase()) identical += 1;
      // Alternate locations of one residue are averaged into one point.
      pts.push(mean(found.map((a): Vec3 => [a.x, a.y, a.z])));
    }
    return pts.length >= MIN_END_ATOMS ? mean(pts) : null;
  };

  const used: { segment: string; ec: Vec3; ic: Vec3 }[] = [];
  for (const h of ends) {
    const ec = endCentroid(h.extracellular);
    const ic = endCentroid(h.intracellular);
    if (ec && ic) used.push({ segment: h.segment, ec, ic });
  }
  if (used.length < MIN_HELICES || !matched) return null;
  const identity = identical / matched;
  if (identity < MIN_IDENTITY) return null;

  const ec = mean(used.map((u) => u.ec));
  const ic = mean(used.map((u) => u.ic));
  const v = sub(ec, ic);
  const span = norm(v);
  if (!(span > 1e-6)) return null;
  const up: Vec3 = [v[0] / span, v[1] / span, v[2] / span];
  // Every helix must cross the membrane in the direction of the whole bundle.
  if (used.some((u) => dot(sub(u.ec, u.ic), up) <= 0)) return null;
  return {
    up,
    center: [(ec[0] + ic[0]) / 2, (ec[1] + ic[1]) / 2, (ec[2] + ic[2]) / 2],
    span,
    helices: used.map((u) => u.segment),
    identity,
    matched,
  };
}

/** Unit quaternion [x, y, z, w] of the shortest rotation that takes unit vector `from` onto unit vector `to`. */
export function quaternionBetween(from: Vec3, to: Vec3): [number, number, number, number] {
  const d = dot(from, to);
  if (d < -0.999999) {
    // Antiparallel: any axis perpendicular to `from` will do.
    const helper: Vec3 = Math.abs(from[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0];
    const axis: Vec3 = [
      from[1] * helper[2] - from[2] * helper[1],
      from[2] * helper[0] - from[0] * helper[2],
      from[0] * helper[1] - from[1] * helper[0],
    ];
    const n = norm(axis);
    return [axis[0] / n, axis[1] / n, axis[2] / n, 0];
  }
  const q: [number, number, number, number] = [
    from[1] * to[2] - from[2] * to[1],
    from[2] * to[0] - from[0] * to[2],
    from[0] * to[1] - from[1] * to[0],
    1 + d,
  ];
  const n = Math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
  return [q[0] / n, q[1] / n, q[2] / n, q[3] / n];
}
