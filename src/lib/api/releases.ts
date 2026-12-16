/** The release archive on disk: one sub-directory per release, described by its index.json. */
import "server-only";
import fs from "node:fs";
import path from "node:path";

/** Directory that holds one sub-directory per release: HELIX7_RELEASE_DIR, or <app>/releases. */
const configured = process.env.HELIX7_RELEASE_DIR;
export const RELEASE_DIR = configured
  ? path.resolve(/* turbopackIgnore: true */ configured)
  : path.join(/* turbopackIgnore: true */ process.cwd(), "releases");

export interface ReleaseFile { file: string; rows: number | null; bytes: number | null; sha256: string | null }

export interface ReleaseInfo {
  /** Directory name; the id used in every address. */
  id: string;
  builtAt: string | null;
  gitCommit: string | null;
  license: string | null;
  /** DOI of an archived deposit, only when index.json records one. */
  doi: string | null;
  sources: Record<string, Record<string, unknown>>;
  counts: Record<string, unknown>;
  files: ReleaseFile[];
}

export interface Archive {
  /** absent: the directory does not exist; empty: it holds no readable release. */
  state: "ok" | "absent" | "empty";
  releases: ReleaseInfo[];
}

/** A release id is one path segment of letters, digits, dot, dash, underscore, and never ".." */
export function validReleaseId(id: string): boolean {
  return /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(id) && !id.includes("..");
}

const str = (v: unknown): string | null => (typeof v === "string" && v ? v : null);
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

function readRelease(id: string): ReleaseInfo | null {
  if (!validReleaseId(id)) return null;
  let index: any;
  try {
    index = JSON.parse(fs.readFileSync(path.join(/* turbopackIgnore: true */ RELEASE_DIR, id, "index.json"), "utf8"));
  } catch {
    return null;
  }
  if (!index || typeof index !== "object") return null;
  const rel = index.release && typeof index.release === "object" ? index.release : {};
  const files: ReleaseFile[] = Array.isArray(index.files)
    ? index.files
        .filter((f: any) => f && typeof f.file === "string")
        .map((f: any) => ({ file: f.file, rows: num(f.rows), bytes: num(f.bytes), sha256: str(f.sha256) }))
    : [];
  return {
    id,
    builtAt: str(rel.builtAt),
    gitCommit: str(rel.gitCommit),
    license: str(rel.license),
    doi: str(index.doi) ?? str(rel.doi),
    sources: index.sources && typeof index.sources === "object" ? index.sources : {},
    counts: index.counts && typeof index.counts === "object" ? index.counts : {},
    files,
  };
}

/** Every release found, newest build first (releases without a build time last, by id). */
export function listReleases(): Archive {
  let names: string[];
  try {
    names = fs.readdirSync(/* turbopackIgnore: true */ RELEASE_DIR, { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
  } catch {
    return { state: "absent", releases: [] };
  }
  const releases = names.map(readRelease).filter((r): r is ReleaseInfo => r !== null);
  releases.sort((a, b) => {
    if (a.builtAt && b.builtAt && a.builtAt !== b.builtAt) return a.builtAt < b.builtAt ? 1 : -1;
    if (Boolean(a.builtAt) !== Boolean(b.builtAt)) return a.builtAt ? -1 : 1;
    return a.id < b.id ? 1 : a.id > b.id ? -1 : 0;
  });
  return { state: releases.length ? "ok" : "empty", releases };
}

export function getRelease(id: string): ReleaseInfo | null {
  return readRelease(id);
}

/** Files every release directory carries beside the data files: the build record and the checksums. */
export const COMPANION_FILES = ["manifest.json", "SHA256SUMS", "README.txt"];

export interface ServedFile { absolute: string; size: number; file: string }

/**
 * Locate a file for download. Returns null unless the release id is valid, the
 * name is listed in that release's index.json or is one of COMPANION_FILES, and the resolved real path is a
 * regular file directly inside the release directory.
 */
export function locateFile(releaseId: string, file: string): ServedFile | null {
  const release = readRelease(releaseId);
  if (!release) return null;
  if (!release.files.some((f) => f.file === file) && !COMPANION_FILES.includes(file)) return null;
  if (file !== path.basename(file) || file.includes("/") || file.includes("\\") || file.includes("\0") || file.startsWith(".")) return null;
  try {
    const dir = fs.realpathSync(path.join(/* turbopackIgnore: true */ RELEASE_DIR, releaseId));
    const root = fs.realpathSync(/* turbopackIgnore: true */ RELEASE_DIR);
    const absolute = fs.realpathSync(path.join(/* turbopackIgnore: true */ dir, file));
    if (path.dirname(dir) !== root || path.dirname(absolute) !== dir) return null;
    const stat = fs.statSync(/* turbopackIgnore: true */ absolute);
    if (!stat.isFile()) return null;
    return { absolute, size: stat.size, file };
  } catch {
    return null;
  }
}

export function contentType(file: string): string {
  if (file.endsWith(".gz")) return "application/gzip";
  if (file.endsWith(".tsv")) return "text/tab-separated-values; charset=utf-8";
  if (file.endsWith(".json")) return "application/json; charset=utf-8";
  if (file.endsWith(".txt")) return "text/plain; charset=utf-8";
  return "application/octet-stream";
}

export const downloadPath = (releaseId: string, file: string) =>
  `/download/${encodeURIComponent(releaseId)}/${encodeURIComponent(file)}`;
