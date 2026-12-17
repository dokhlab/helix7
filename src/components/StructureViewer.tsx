"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Loader2, Pause, Play, RotateCcw } from "lucide-react";
import { ligandSelection } from "@/lib/hetGroups";
import type { ResidueRow, StructureLigand } from "@/lib/types";
import {
  helixEnds,
  membraneAxis,
  quaternionBetween,
  type CaAtom,
  type MembraneAxis,
} from "@/lib/membraneOrientation";

declare global {
  interface Window {
    $3Dmol?: {
      createViewer: (
        el: HTMLElement,
        cfg: Record<string, unknown>,
      ) => Molstar3DViewer;
    };
  }
}

interface Molstar3DViewer {
  addModel: (data: string, format: string) => void;
  setStyle: (sel: Record<string, unknown>, style: Record<string, unknown>) => void;
  addSurface?: (type: unknown, cfg: Record<string, unknown>) => void;
  zoomTo: () => void;
  render: () => void;
  spin: (axis: boolean | string | { x: number; y: number; z: number }) => void;
  addLabel?: (text: string, options: Record<string, unknown>) => unknown;
  clear: () => void;
  setBackgroundColor: (c: number, a?: number) => void;
  getView: () => number[];
  setView: (view: number[]) => void;
  selectedAtoms: (sel: Record<string, unknown>) => ViewerAtom[];
}

interface ViewerAtom {
  chain?: string;
  resn?: string;
  resi?: number;
  hetflag?: boolean;
  x?: number;
  y?: number;
  z?: number;
}

/**
 * Membrane normal of the loaded model, from the residue table. Only the
 * preferred chain is tried when GPCRdb names one; otherwise every chain is
 * tried and the one matching the most helices wins. Null means "not
 * determined", and the caller must then leave the view alone.
 */
function findMembraneAxis(
  viewer: Molstar3DViewer,
  residues: ResidueRow[] | null | undefined,
  preferredChain: string | undefined,
): (MembraneAxis & { chain: string }) | null {
  if (!residues?.length) return null;
  const ends = helixEnds(residues);
  if (!ends.length) return null;
  const byChain = new Map<string, CaAtom[]>();
  for (const a of viewer.selectedAtoms({ atom: "CA" })) {
    if (a.hetflag || a.resi == null || a.x == null || a.y == null || a.z == null) continue;
    const chain = a.chain ?? "";
    if (preferredChain && chain !== preferredChain) continue;
    const list = byChain.get(chain) ?? [];
    list.push({ resi: Number(a.resi), resn: a.resn ?? "", x: a.x, y: a.y, z: a.z });
    byChain.set(chain, list);
  }
  let best: (MembraneAxis & { chain: string }) | null = null;
  for (const [chain, atoms] of byChain) {
    const axis = membraneAxis(ends, atoms);
    if (!axis) continue;
    if (!best || axis.helices.length > best.helices.length || (axis.helices.length === best.helices.length && axis.matched > best.matched)) {
      best = { ...axis, chain };
    }
  }
  return best;
}

/** The rotation axis that keeps the membrane normal vertical: the normal itself when known, else 3Dmol's default. */
const spinAxis = (axis: MembraneAxis | null) =>
  axis ? { x: axis.up[0], y: axis.up[1], z: axis.up[2] } : "y";

type Coloring = "spectrum" | "chain";

/**
 * Cartoon in the chosen coloring; the ligand(s) as sticks when shown. Every
 * other hetero group (lipids, detergents, water, glycans…) stays hidden.
 */
function applyStyle(
  viewer: Molstar3DViewer,
  coloring: Coloring,
  ligands: boolean,
  ligandSel: Record<string, unknown>,
) {
  const cartoon =
    coloring === "spectrum"
      ? { color: "spectrum", thickness: 0.6, arrows: true }
      : { colorscheme: "chain", thickness: 0.6, arrows: true };
  viewer.setStyle({}, { cartoon });
  viewer.setStyle({ hetflag: true }, {});
  if (ligands) viewer.setStyle(ligandSel, { stick: { colorscheme: "greenCarbon", radius: 0.25 } });
  viewer.render();
}

function ControlButton({
  onClick,
  pressed,
  title,
  children,
}: {
  onClick: () => void;
  pressed?: boolean;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      aria-pressed={pressed}
      className={`flex items-center gap-1.5 rounded-md px-2 py-1 text-xs transition-colors ${
        pressed
          ? "bg-[var(--color-surface-3)] text-[var(--color-ink)]"
          : "text-[var(--color-ink-muted)] hover:bg-[var(--color-surface-2)] hover:text-[var(--color-ink)]"
      }`}
    >
      {children}
    </button>
  );
}

/**
 * 3Dmol.js 3.0.0, served from this site (public/vendor/3dmol-3.0.0, the build
 * file of the npm package 3dmol@3.0.0, BSD-3-Clause). A fixed copy, so the
 * viewer does not change when the upstream build does.
 */
export const THREEDMOL_VERSION = "3.0.0";
const CDN = `/vendor/3dmol-${THREEDMOL_VERSION}/3Dmol-min.js`;
let scriptPromise: Promise<void> | null = null;

function load3Dmol(): Promise<void> {
  if (typeof window !== "undefined" && window.$3Dmol) return Promise.resolve();
  scriptPromise ??= new Promise<void>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = CDN;
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("failed to load 3Dmol.js"));
    document.head.appendChild(s);
  });
  return scriptPromise;
}

/** The current model file of the AlphaFold DB entry named in a stored file URL (AF-<accession>-F1). */
async function currentAlphaFoldModel(storedUrl: string): Promise<{ cifUrl: string; version?: string } | null> {
  const entry = /\/(AF-([A-Z0-9]+)-F1)-model_v\d+\.cif$/.exec(storedUrl);
  if (!entry) return null;
  try {
    const res = await fetch(`https://alphafold.ebi.ac.uk/api/prediction/${entry[2]}`);
    if (!res.ok) return null;
    const models = (await res.json()) as { modelEntityId?: string; cifUrl?: string; latestVersion?: number }[];
    const model = Array.isArray(models) ? models.find((m) => m.modelEntityId === entry[1] && m.cifUrl) : undefined;
    return model?.cifUrl
      ? { cifUrl: model.cifUrl, version: model.latestVersion != null ? String(model.latestVersion) : undefined }
      : null;
  } catch {
    return null;
  }
}

/**
 * Interactive 3D cartoon of a GPCR, rendered with 3Dmol.js. Falls back from an
 * experimental PDB structure to the AlphaFold model when no structure exists,
 * so every receptor shows something. Chain is rainbow-colored N→C so the seven
 * transmembrane helices read clearly.
 */
export function StructureViewer({
  pdbId,
  alphafoldUrl,
  gene,
  ligands: curated = [],
  residues,
  preferredChain,
}: {
  pdbId?: string;
  alphafoldUrl?: string;
  gene: string;
  /** GPCRdb's curated ligands for this structure; only these are drawn. */
  ligands?: StructureLigand[];
  /** GPCRdb residue table of this receptor; used to put the extracellular side up. */
  residues?: ResidueRow[] | null;
  /** Receptor chain of the experimental structure, as curated by GPCRdb. */
  preferredChain?: string;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<Molstar3DViewer | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [source, setSource] = useState<string>("");
  const [spinning, setSpinning] = useState(true);
  const [coloring, setColoring] = useState<Coloring>("spectrum");
  const [ligands, setLigands] = useState(true);
  const [content, setContent] = useState({ chains: 0, hasLigands: false });
  const homeView = useRef<number[] | null>(null);
  const axisRef = useRef<MembraneAxis | null>(null);
  const [oriented, setOriented] = useState<{ chain: string; helices: string[] } | null>(null);
  const residuesRef = useRef(residues);
  residuesRef.current = residues;
  // "alprenolol (antagonist)"; GPCRdb sometimes names a ligand only by its ChEMBL id, so use the PDB code then.
  const ligandLabel = curated
    .filter((l) => l.pdbChemId)
    .map((l) => {
      const name = /^CHEMBL\d+$/i.test(l.name) ? l.pdbChemId : l.name;
      return l.function ? `${name} (${l.function.toLowerCase()})` : name;
    })
    .join(", ");
  const chemIds = curated.map((l) => l.pdbChemId ?? "").filter(Boolean).join(",");
  const ligandSel = useMemo(() => ligandSelection(chemIds ? chemIds.split(",") : []), [chemIds]);
  const styleRef = useRef({ coloring, ligands, spinning, ligandSel });
  styleRef.current = { coloring, ligands, spinning, ligandSel };

  // Respect a system-wide "reduce motion" preference: start still.
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) setSpinning(false);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      setStatus("loading");
      try {
        await load3Dmol();
        if (cancelled || !hostRef.current || !window.$3Dmol) return;

        // Fetch structure text: RCSB for experimental, else AlphaFold CIF.
        let data: string;
        let format: string;
        if (pdbId) {
          // Many newer/large entries have no legacy .pdb file — mmCIF is always
          // available — so try .pdb first, then fall back to .cif.
          let res = await fetch(`https://files.rcsb.org/download/${pdbId}.pdb`);
          format = "pdb";
          if (!res.ok) {
            res = await fetch(`https://files.rcsb.org/download/${pdbId}.cif`);
            format = "cif";
          }
          if (!res.ok) throw new Error("structure fetch failed");
          data = await res.text();
          setSource(`PDB ${pdbId}`);
        } else if (alphafoldUrl) {
          let res = await fetch(alphafoldUrl);
          let version = /model_v(\d+)\.cif$/.exec(alphafoldUrl)?.[1];
          if (!res.ok) {
            // The stored file name carries a database version that AlphaFold DB may have retired;
            // ask the database for the current file of the same entry.
            const current = await currentAlphaFoldModel(alphafoldUrl);
            if (!current) throw new Error("alphafold fetch failed");
            res = await fetch(current.cifUrl);
            version = current.version;
          }
          if (!res.ok) throw new Error("alphafold fetch failed");
          data = await res.text();
          format = "cif";
          setSource(version ? `AlphaFold model (AlphaFold DB v${version})` : "AlphaFold model");
        } else {
          throw new Error("no structure");
        }
        if (cancelled) return;

        hostRef.current.innerHTML = "";
        // The canvas follows the theme in force when the structure loads.
        const lightTheme = document.documentElement.dataset.theme === "light";
        const canvasBg = lightTheme ? "#ffffff" : "#04060a";
        const labelInk = lightTheme ? "#3f4d61" : "#93a3b8";
        const viewer = window.$3Dmol.createViewer(hostRef.current, {
          backgroundColor: canvasBg,
        });
        viewerRef.current = viewer;
        viewer.addModel(data, format);
        const { coloring: c, ligands: l, spinning: sp, ligandSel: sel } = styleRef.current;
        applyStyle(viewer, c, l, sel);
        viewer.zoomTo();
        // Default view: membrane normal vertical, extracellular side at the top.
        // The file's own frame is arbitrary, so without an axis nothing is rotated.
        const axis = findMembraneAxis(viewer, residuesRef.current, pdbId ? preferredChain : undefined);
        axisRef.current = axis;
        if (axis) {
          const view = viewer.getView();
          const q = quaternionBetween(axis.up, [0, 1, 0]);
          view[4] = q[0];
          view[5] = q[1];
          view[6] = q[2];
          view[7] = q[3];
          viewer.setView(view);
          const at = (sign: number) => ({
            x: axis.center[0] + sign * (axis.span / 2 + 14) * axis.up[0],
            y: axis.center[1] + sign * (axis.span / 2 + 14) * axis.up[1],
            z: axis.center[2] + sign * (axis.span / 2 + 14) * axis.up[2],
          });
          const label = {
            fontSize: 11,
            fontColor: labelInk,
            backgroundColor: canvasBg,
            backgroundOpacity: 0.7,
            borderThickness: 0,
            inFront: true,
            alignment: "center",
          };
          viewer.addLabel?.("extracellular", { ...label, position: at(1) });
          viewer.addLabel?.("intracellular", { ...label, position: at(-1) });
        }
        viewer.render();
        homeView.current = viewer.getView();
        viewer.spin(sp ? spinAxis(axis) : false);
        if (hostRef.current) {
          // Read by the browser checks: the oriented home view and what it was computed from.
          hostRef.current.dataset.orientation = axis ? "oriented" : "undetermined";
          hostRef.current.dataset.homeView = JSON.stringify(homeView.current);
          hostRef.current.dataset.membraneUp = axis ? JSON.stringify(axis.up) : "";
          hostRef.current.dataset.orientationChain = axis?.chain ?? "";
          hostRef.current.dataset.orientationHelices = axis?.helices.join(",") ?? "";
          // Handle for the browser checks, which project residues with the library's own camera.
          (hostRef.current as HTMLDivElement & { __helix7Viewer?: Molstar3DViewer }).__helix7Viewer = viewer;
        }
        const chains = new Set(viewer.selectedAtoms({}).map((a) => a.chain)).size;
        const hasLigands = viewer.selectedAtoms(sel).length > 0;
        if (!cancelled) {
          setContent({ chains, hasLigands });
          setOriented(axis ? { chain: axis.chain, helices: axis.helices } : null);
          setStatus("ready");
        }
      } catch {
        if (!cancelled) setStatus("error");
      }
    }

    run();
    return () => {
      cancelled = true;
      try {
        viewerRef.current?.clear();
      } catch {
        /* noop */
      }
    };
  }, [pdbId, alphafoldUrl, preferredChain]);

  useEffect(() => {
    if (status === "ready") viewerRef.current?.spin(spinning ? spinAxis(axisRef.current) : false);
  }, [spinning, status]);

  useEffect(() => {
    if (status === "ready" && viewerRef.current) applyStyle(viewerRef.current, coloring, ligands, ligandSel);
  }, [coloring, ligands, ligandSel, status]);

  const resetView = () => {
    const viewer = viewerRef.current;
    if (!viewer) return;
    if (homeView.current) viewer.setView(homeView.current);
    else viewer.zoomTo();
    viewer.render();
  };

  return (
    <div className="relative overflow-hidden rounded-[var(--radius-panel)] border border-[var(--color-line)] bg-[var(--color-void)]">
      <div
        ref={hostRef}
        className="relative h-[380px] w-full"
        style={{ position: "relative" }}
      />
      {status === "loading" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-sm text-[var(--color-ink-muted)]">
          <Loader2 className="animate-spin text-[var(--color-helix)]" size={22} />
          Loading 3D structure…
        </div>
      )}
      {status === "error" && (
        <div className="absolute inset-0 flex items-center justify-center px-6 text-center text-sm text-[var(--color-ink-faint)]">
          No structure file could be loaded for {gene}: its source did not return one.
        </div>
      )}
      {status === "ready" && (
        <>
          <div className="pointer-events-none absolute left-3 top-3 max-w-[36%] rounded-md bg-[color-mix(in_oklab,var(--color-void)_70%,transparent)] px-2 py-1 text-xs text-[var(--color-ink-muted)] backdrop-blur">
            {source}
            {content.hasLigands && ligandLabel && (
              <span className="text-[var(--color-ink-faint)]"> · {ligandLabel}</span>
            )}
          </div>
          <div className="absolute bottom-3 left-3 flex flex-wrap items-center gap-0.5 rounded-lg border border-[var(--color-line)] bg-[color-mix(in_oklab,var(--color-void)_75%,transparent)] p-0.5 backdrop-blur">
            <ControlButton
              onClick={() => setSpinning((v) => !v)}
              title={spinning ? "Stop rotation" : "Start rotation"}
            >
              {spinning ? <Pause size={13} /> : <Play size={13} />}
              {spinning ? "Stop" : "Spin"}
            </ControlButton>
            <ControlButton
              onClick={resetView}
              title={oriented ? "Reset to the default view (extracellular side up) and zoom" : "Reset orientation and zoom"}
            >
              <RotateCcw size={13} />
              Reset
            </ControlButton>
            {content.chains > 1 && (
              <>
                <span className="mx-1 h-4 w-px bg-[var(--color-line)]" />
                <ControlButton
                  onClick={() => setColoring("spectrum")}
                  pressed={coloring === "spectrum"}
                  title="Rainbow from N- to C-terminus"
                >
                  Rainbow
                </ControlButton>
                <ControlButton
                  onClick={() => setColoring("chain")}
                  pressed={coloring === "chain"}
                  title="One color per chain (receptor, G protein, antibody…)"
                >
                  Chains
                </ControlButton>
              </>
            )}
            {content.hasLigands && (
              <>
                <span className="mx-1 h-4 w-px bg-[var(--color-line)]" />
                <ControlButton
                  onClick={() => setLigands((v) => !v)}
                  pressed={ligands}
                  title={ligands ? "Hide bound ligands" : "Show bound ligands as sticks"}
                >
                  Ligands
                </ControlButton>
              </>
            )}
          </div>
          <div
            className="absolute right-3 top-3 max-w-[45%] cursor-help rounded-md bg-[color-mix(in_oklab,var(--color-void)_70%,transparent)] px-2 py-1 text-right text-[10px] text-[var(--color-ink-faint)] backdrop-blur"
            data-testid="orientation-note"
            title={
              oriented
                ? `Membrane normal from the ends of ${oriented.helices.join(", ")} (chain ${oriented.chain}), using GPCRdb segment annotation.`
                : "The transmembrane helices could not be matched to this structure by residue number, so the file's own orientation is shown."
            }
          >
            {oriented ? "default view: extracellular side up" : "orientation not determined"}
          </div>
          <div className="pointer-events-none absolute bottom-3 right-3 hidden rounded-md bg-[color-mix(in_oklab,var(--color-void)_70%,transparent)] px-2 py-1 text-[10px] text-[var(--color-ink-faint)] backdrop-blur sm:block">
            drag to rotate · scroll to zoom
          </div>
        </>
      )}
    </div>
  );
}
