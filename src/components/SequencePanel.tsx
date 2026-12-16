"use client";

import { useMemo, useRef, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { ResidueTable } from "@/lib/types";
import { segmentRuns } from "@/lib/membraneOrientation";

const PER_ROW = 50;
const BLOCK = 10;

/* Okabe–Ito hues for the seven helices; loops and termini in neutral tones. */
const TM_COLORS = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7"];

function segmentColor(segment: string): string | null {
  const tm = /^TM(\d+)$/i.exec(segment);
  if (tm) return TM_COLORS[(Number(tm[1]) - 1) % TM_COLORS.length];
  if (/^ECL/i.test(segment)) return "#cbd5e1";
  if (/^ICL/i.test(segment)) return "#64748b";
  if (/^H8$/i.test(segment)) return "#a78bfa";
  if (/^(N|C)-term$/i.test(segment)) return null;
  return "#94a3b8";
}

/**
 * The receptor sequence in rows of 50, each residue banded by its GPCRdb
 * protein segment. Hovering or focusing a residue reads out its position,
 * segment and generic number; arrow keys move along the sequence. Everything
 * shown comes from the stored residue table; nothing is inferred here.
 */
export function SequencePanel({
  table,
  entryName,
  gene,
  uniprotSequence,
}: {
  table: ResidueTable | null;
  /** GPCRdb entry name, e.g. drd2_human. */
  entryName: string;
  gene: string;
  /** The sequence stored with the receptor record, to flag a table that does not match it. */
  uniprotSequence?: string;
}) {
  const [focused, setFocused] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const residues = table?.residues ?? [];

  const legend = useMemo(
    () =>
      segmentRuns(residues).map((run) => ({
        segment: run.segment,
        from: run.rows[0][0],
        to: run.rows[run.rows.length - 1][0],
      })),
    [residues],
  );
  const numbered = useMemo(() => residues.filter((r) => r[3]).length, [residues]);
  const rows = useMemo(() => {
    const out: number[][] = [];
    for (let i = 0; i < residues.length; i += PER_ROW) {
      out.push(Array.from({ length: Math.min(PER_ROW, residues.length - i) }, (_, k) => i + k));
    }
    return out;
  }, [residues]);

  const source = (
    <a
      href={`https://gpcrdb.org/protein/${entryName}/`}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-[var(--color-helix)] hover:underline"
    >
      GPCRdb
      <ExternalLink size={11} />
    </a>
  );

  if (!table || !residues.length) {
    return (
      <div className="panel p-5" data-testid="sequence-panel">
        <div className="mono-label mb-1">Residue annotation</div>
        <h2 className="text-lg font-semibold tracking-tight">Sequence &amp; generic numbering</h2>
        <p className="mt-3 text-sm text-[var(--color-ink-muted)]" data-testid="sequence-empty">
          Generic numbering not loaded for this receptor. See {source} for the residue table of {gene}.
        </p>
      </div>
    );
  }

  const shown = hovered ?? focused;
  const [n, aa, segment, generic] = residues[shown];
  const mismatch =
    uniprotSequence != null && uniprotSequence.length > 0 && uniprotSequence !== residues.map((r) => r[1]).join("");

  const move = (to: number) => {
    const next = Math.max(0, Math.min(residues.length - 1, to));
    setFocused(next);
    gridRef.current?.querySelector<HTMLElement>(`[data-i="${next}"]`)?.focus();
  };
  const onKeyDown = (e: React.KeyboardEvent) => {
    const step: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: PER_ROW, ArrowUp: -PER_ROW };
    if (e.key in step) move(focused + step[e.key]);
    else if (e.key === "Home") move(0);
    else if (e.key === "End") move(residues.length - 1);
    else return;
    e.preventDefault();
  };

  return (
    <div className="panel p-5" data-testid="sequence-panel">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <div className="mono-label mb-1">Residue annotation</div>
          <h2 className="text-lg font-semibold tracking-tight">Sequence &amp; generic numbering</h2>
        </div>
        <p className="max-w-xl text-xs leading-relaxed text-[var(--color-ink-faint)]" data-testid="sequence-source">
          {residues.length} residues, {numbered} with a generic number. Segments and generic residue numbers are
          shown as stored from {source}. Numbering scheme:{" "}
          {table.scheme ? (
            <span className="text-[var(--color-ink-muted)]">{table.scheme}</span>
          ) : (
            <span>not recorded in this data build</span>
          )}
          .
        </p>
      </div>

      <div
        className="mb-3 flex min-h-[2.25rem] flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-[var(--color-line)] bg-[var(--color-surface-2)] px-3 py-1.5 text-sm"
        aria-live="polite"
        data-testid="sequence-readout"
      >
        <span className="numeric font-semibold text-[var(--color-ink)]">
          {aa}
          {n}
        </span>
        <span className="flex items-center gap-1.5 text-[var(--color-ink-muted)]">
          <span
            className="h-2.5 w-2.5 rounded-sm border border-[var(--color-line-bright)]"
            style={{ background: segmentColor(segment) ?? "transparent" }}
          />
          {segment}
        </span>
        <span className="text-[var(--color-ink-muted)]">
          {generic ? (
            <>
              generic number <span className="numeric font-semibold text-[var(--color-ink)]">{generic}</span>
            </>
          ) : (
            "no generic number assigned"
          )}
        </span>
        <span className="ml-auto hidden text-[10px] text-[var(--color-ink-faint)] sm:block">
          hover a residue, or focus one and use the arrow keys
        </span>
      </div>

      <div className="overflow-x-auto">
        <div
          ref={gridRef}
          role="group"
          aria-label={`Sequence of ${gene} with protein segments and generic residue numbers`}
          className="numeric inline-block text-[13px] leading-none"
          onKeyDown={onKeyDown}
          onMouseLeave={() => setHovered(null)}
        >
          {rows.map((row) => (
            <div key={row[0]} className="flex items-center whitespace-nowrap py-[3px]">
              <span className="w-12 shrink-0 pr-2 text-right text-[11px] text-[var(--color-ink-faint)]">
                {residues[row[0]][0]}
              </span>
              {row.map((i) => {
                const [num, letter, seg, gn] = residues[i];
                const color = segmentColor(seg);
                const label = `${letter}${num}, ${seg}, ${gn ? `generic number ${gn}` : "no generic number assigned"}`;
                return (
                  <button
                    key={i}
                    type="button"
                    data-i={i}
                    tabIndex={i === focused ? 0 : -1}
                    aria-label={label}
                    title={label}
                    onFocus={() => setFocused(i)}
                    onMouseEnter={() => setHovered(i)}
                    className={`h-[22px] w-[15px] text-center outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-ink)] ${
                      i % BLOCK === BLOCK - 1 ? "mr-2" : ""
                    } ${gn ? "text-[var(--color-ink)]" : "text-[var(--color-ink-muted)]"} ${
                      i === shown ? "ring-1 ring-[var(--color-ink-muted)]" : ""
                    }`}
                    style={
                      color
                        ? {
                            background: `color-mix(in oklab, ${color} 22%, transparent)`,
                            boxShadow: `inset 0 -3px 0 ${color}`,
                          }
                        : undefined
                    }
                  >
                    {letter}
                  </button>
                );
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-x-3 gap-y-1.5 text-xs text-[var(--color-ink-muted)]" data-testid="sequence-legend">
        {legend.map((l) => (
          <span key={`${l.segment}-${l.from}`} className="flex items-center gap-1.5">
            <span
              className="h-2.5 w-2.5 rounded-sm border border-[var(--color-line-bright)]"
              style={{ background: segmentColor(l.segment) ?? "transparent" }}
            />
            <span className="font-semibold text-[var(--color-ink)]">{l.segment}</span>
            <span className="numeric text-[var(--color-ink-faint)]">
              {l.from}–{l.to}
            </span>
          </span>
        ))}
      </div>
      <p className="mt-2 text-xs text-[var(--color-ink-faint)]">
        Residues in muted type carry no generic number in the source table.
      </p>
      {mismatch && (
        <p className="mt-2 text-xs text-[var(--color-inverse)]" data-testid="sequence-mismatch">
          The residue table does not match the sequence stored for {gene} in Helix7 ({uniprotSequence!.length}{" "}
          residues); positions above follow the residue table.
        </p>
      )}
    </div>
  );
}
