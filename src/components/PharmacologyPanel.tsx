"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import { Search, X } from "lucide-react";
import { ACTION_COLOR, ACTION_ORDER, formatAffinity } from "@/lib/constants";
import type { ApprovalRef, Bioactivity } from "@/lib/types";
import { MeasurementDetail, RecordReference, SourceRecordLink, SpeciesCell, StateBadge } from "./PharmacologyRecord";

const PAGE_SIZE = 100;
const ASSAY_ORDER = ["Ki", "Kd", "IC50", "EC50", "Mechanism"];

/** All records of one compound at this receptor. */
interface Compound {
  ligandId: string;
  name: string;
  action: string;
  actionSource?: string | null;
  actionConflict?: boolean;
  actionsAll?: { action: string; source: string }[];
  isApprovedDrug: boolean;
  approvalRefs: ApprovalRef[];
  isEndogenous: boolean;
  best: number; // highest pValue across assay types, -1 if none
  records: Bioactivity[];
}

function groupByCompound(records: Bioactivity[]): Compound[] {
  const map = new Map<string, Compound>();
  for (const r of records) {
    let c = map.get(r.ligandId);
    if (!c) {
      c = {
        ligandId: r.ligandId,
        name: r.ligandName,
        action: r.action,
        actionSource: r.actionSource,
        actionConflict: r.actionConflict,
        actionsAll: r.actionsAll,
        isApprovedDrug: Boolean(r.isApprovedDrug),
        approvalRefs: r.approvalRefs ?? [],
        isEndogenous: false,
        best: -1,
        records: [],
      };
      map.set(r.ligandId, c);
    }
    c.records.push(r);
    c.isEndogenous = c.isEndogenous || Boolean(r.isEndogenous);
    if (r.pValue != null && r.pValue > c.best) c.best = r.pValue;
  }
  const rank = (t: string) => {
    const i = ASSAY_ORDER.indexOf(t);
    return i === -1 ? ASSAY_ORDER.length : i;
  };
  for (const c of map.values()) c.records.sort((a, b) => rank(a.assayType) - rank(b.assayType));
  return [...map.values()];
}

/**
 * Ligand pharmacology. One row per compound; under it one line per assay type,
 * each with the receptor species the source states, the reference, and the
 * identifier of the source record the value was taken from.
 */
export function PharmacologyPanel({
  records: initial,
  receptorId,
  totalCompounds,
}: {
  records: Bioactivity[];
  receptorId: string;
  totalCompounds: number;
}) {
  const [records, setRecords] = useState(initial);
  const [loadState, setLoadState] = useState<"default" | "loading" | "all" | "error">("default");
  const compounds = useMemo(() => groupByCompound(records), [records]);
  const partial = loadState !== "all" && totalCompounds > compounds.length;
  const loadAll = () => {
    setLoadState("loading");
    fetch(`/api/record-list/${receptorId}`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data: { records: Bioactivity[] }) => {
        setRecords(data.records);
        setLoadState("all");
      })
      .catch(() => setLoadState("error"));
  };
  const [filter, setFilter] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [assay, setAssay] = useState("");
  const [minNm, setMinNm] = useState("");
  const [maxNm, setMaxNm] = useState("");
  const [approvedOnly, setApprovedOnly] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<string | null>(null);

  const actionCounts = useMemo(() => {
    const m = new Map<string, number>();
    for (const c of compounds) m.set(c.action, (m.get(c.action) ?? 0) + 1);
    return m;
  }, [compounds]);
  // Known actions in a fixed order, then any other term a source uses (shown verbatim), then "Not annotated".
  const actionChips = useMemo(() => {
    const known: string[] = ACTION_ORDER.filter((a) => a !== "Not annotated" && actionCounts.has(a));
    const other = [...actionCounts.keys()].filter((a) => !ACTION_ORDER.includes(a as never)).sort();
    return [...known, ...other, ...(actionCounts.has("Not annotated") ? ["Not annotated"] : [])];
  }, [actionCounts]);
  const approvedCount = useMemo(() => compounds.filter((c) => c.isApprovedDrug).length, [compounds]);
  const assayTypes = useMemo(
    () => [...new Set(records.map((r) => r.assayType))].filter(Boolean).sort(),
    [records],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const min = minNm.trim() === "" ? null : Number(minNm);
    const max = maxNm.trim() === "" ? null : Number(maxNm);
    const inRange = (r: Bioactivity) => {
      if (assay && r.assayType !== assay) return false;
      if (min != null || max != null) {
        if (r.valueNm == null) return false;
        if (min != null && !Number.isNaN(min) && r.valueNm < min) return false;
        if (max != null && !Number.isNaN(max) && r.valueNm > max) return false;
      }
      return true;
    };
    const needsRecord = assay !== "" || min != null || max != null;
    return compounds
      .filter((c) => {
        if (filter && c.action !== filter) return false;
        if (approvedOnly && !c.isApprovedDrug) return false;
        if (q && !c.name.toLowerCase().includes(q)) return false;
        if (needsRecord && !c.records.some(inRange)) return false;
        return true;
      })
      .sort((a, b) => b.best - a.best || a.name.localeCompare(b.name));
  }, [compounds, filter, approvedOnly, assay, query, minNm, maxNm]);

  useEffect(() => {
    setPage(1);
  }, [filter, approvedOnly, assay, query, minNm, maxNm, showAll]);

  const pageCount = showAll ? 1 : Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pageStart = showAll ? 0 : (currentPage - 1) * PAGE_SIZE;
  const pageRows = showAll ? filtered : filtered.slice(pageStart, pageStart + PAGE_SIZE);
  const filtersActive =
    filter !== null || query !== "" || assay !== "" || minNm !== "" || maxNm !== "" || approvedOnly;

  const quant = useMemo(
    () => filtered.flatMap((c) => c.records.filter((r) => r.pValue != null)),
    [filtered],
  );
  const pMin = 3;
  const pMax = 12;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <Chip active={filter === null} onClick={() => setFilter(null)}>
          All compounds <span className="opacity-60">{compounds.length}</span>
        </Chip>
        {actionChips.map((a) => (
          <Chip
            key={a}
            active={filter === a}
            color={ACTION_COLOR[a]}
            onClick={() => setFilter(filter === a ? null : a)}
          >
            {a} <span className="opacity-60">{actionCounts.get(a)}</span>
          </Chip>
        ))}
        <label className="ml-auto inline-flex cursor-pointer items-center gap-2 rounded-lg border border-[var(--color-line)] px-2.5 py-1 text-xs text-[var(--color-ink-muted)]">
          <input
            type="checkbox"
            checked={approvedOnly}
            onChange={(e) => setApprovedOnly(e.target.checked)}
            className="accent-[var(--color-tclin)]"
          />
          Approved drugs only <span className="opacity-60">{approvedCount}</span>
        </label>
      </div>
      {partial && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] px-3 py-2 text-xs text-[var(--color-ink-muted)]">
          <span>
            Showing {compounds.length.toLocaleString()} of {totalCompounds.toLocaleString()} compounds:
            every compound curated by GtoPdb and the most potent others.
          </span>
          <button
            onClick={loadAll}
            disabled={loadState === "loading"}
            className="rounded-md border border-[var(--color-helix)] px-2.5 py-1 font-medium text-[var(--color-helix)] disabled:opacity-50"
          >
            {loadState === "loading" ? "Loading…" : `Load all ${totalCompounds.toLocaleString()} compounds`}
          </button>
          {loadState === "error" && <span>Could not load the full list; try again.</span>}
        </div>
      )}
      <p className="text-xs leading-relaxed text-[var(--color-ink-faint)]">
        Action is shown only where GtoPdb or ChEMBL annotates it for this receptor; it is never
        inferred from an assay. Each value is the representative of the measurements behind it
        (count and range are given when there is more than one); select the count to list them.
      </p>

      {quant.length > 0 && (
        <div className="panel p-4">
          <div className="mono-label mb-3 flex items-center justify-between">
            <span>Potency · higher is more potent (−log₁₀ M)</span>
            <span>
              {quant.length} values{quant.length > 800 ? " · 800 most potent drawn" : ""}
            </span>
          </div>
          <div className="relative h-16">
            {[4, 6, 8, 10, 12].map((p) => (
              <div
                key={p}
                className="absolute top-0 flex h-full flex-col justify-between"
                style={{ left: `${((p - pMin) / (pMax - pMin)) * 100}%` }}
              >
                <div className="h-full w-px bg-[var(--color-line)]" />
                <span className="absolute -bottom-4 -translate-x-1/2 text-[10px] text-[var(--color-ink-faint)]">
                  {p}
                </span>
              </div>
            ))}
            {quant.slice(0, 800).map((r, i) => {
              const x = ((Math.min(pMax, Math.max(pMin, r.pValue!)) - pMin) / (pMax - pMin)) * 100;
              return (
                <div
                  key={r._id ?? i}
                  className="absolute h-2.5 w-2.5 -translate-x-1/2 rounded-full ring-1 ring-[var(--color-void)]"
                  style={{
                    left: `${x}%`,
                    top: `${15 + ((i * 37) % 60)}%`,
                    background: ACTION_COLOR[r.action] ?? "var(--color-ink-faint)",
                  }}
                  title={`${r.ligandName} · ${r.assayType} ${formatAffinity(r.valueNm)} · ${r.action}`}
                />
              );
            })}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search
            size={14}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-ink-faint)]"
          />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search compounds by name…"
            className="w-full rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] py-2 pl-9 pr-3 text-sm text-[var(--color-ink)] placeholder:text-[var(--color-ink-faint)] focus:border-[var(--color-helix)] focus:outline-none"
          />
        </div>
        <select
          value={assay}
          onChange={(e) => setAssay(e.target.value)}
          className="rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] px-3 py-2 text-sm text-[var(--color-ink)] focus:border-[var(--color-helix)] focus:outline-none"
          aria-label="Filter by assay type"
        >
          <option value="">All assay types</option>
          {assayTypes.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <div className="flex items-center gap-1.5 rounded-lg border border-[var(--color-line)] bg-[var(--color-surface)] px-3 py-1.5 text-sm">
          <span className="mono-label whitespace-nowrap">Value nM</span>
          <input
            type="number"
            inputMode="decimal"
            min={0}
            value={minNm}
            onChange={(e) => setMinNm(e.target.value)}
            placeholder="min"
            className="numeric w-16 bg-transparent text-right text-[var(--color-ink)] placeholder:text-[var(--color-ink-faint)] focus:outline-none"
          />
          <span className="text-[var(--color-ink-faint)]">–</span>
          <input
            type="number"
            inputMode="decimal"
            min={0}
            value={maxNm}
            onChange={(e) => setMaxNm(e.target.value)}
            placeholder="max"
            className="numeric w-16 bg-transparent text-right text-[var(--color-ink)] placeholder:text-[var(--color-ink-faint)] focus:outline-none"
          />
        </div>
        {filtersActive && (
          <button
            onClick={() => {
              setFilter(null);
              setQuery("");
              setAssay("");
              setMinNm("");
              setMaxNm("");
              setApprovedOnly(false);
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-[var(--color-line)] px-2.5 py-2 text-xs text-[var(--color-ink-muted)] transition-colors hover:border-[var(--color-line-bright)] hover:text-[var(--color-ink)]"
          >
            <X size={13} /> Clear
          </button>
        )}
      </div>

      <div className="panel overflow-hidden">
        <div className={showAll ? "overflow-x-auto" : "max-h-[640px] overflow-auto"}>
          <table className="w-full min-w-[1080px] table-fixed text-sm">
            <colgroup>
              <col style={{ width: "19%" }} />
              <col style={{ width: "13%" }} />
              <col style={{ width: "17%" }} />
              <col style={{ width: "13%" }} />
              <col style={{ width: "11%" }} />
              <col style={{ width: "14%" }} />
              <col style={{ width: "13%" }} />
            </colgroup>
            <thead className="sticky top-0 z-10 bg-[var(--color-surface)]">
              <tr className="border-b border-[var(--color-line)] text-left">
                {["Compound", "Action", "Assay", "Value", "Species", "Reference", "Source record"].map(
                  (label) => (
                    <th
                      key={label}
                      className={`mono-label px-3 py-2 font-normal ${label === "Value" ? "text-right" : ""}`}
                    >
                      {label}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {pageRows.map((c) => (
                <Fragment key={c.ligandId}>
                  {c.records.map((r, i) => (
                    <Fragment key={r._id ?? `${c.ligandId}-${r.assayType}`}>
                      <tr
                        className={`hover:bg-[var(--color-surface-2)] ${
                          i === c.records.length - 1 && open !== r._id
                            ? "border-b border-[var(--color-line)]/40"
                            : ""
                        }`}
                      >
                        {i === 0 && (
                          <>
                            <td rowSpan={c.records.length} className="break-words px-3 py-2 align-top">
                              <span className="font-medium">{c.name}</span>
                              {c.isApprovedDrug && (
                                <span className="ml-2 rounded bg-[color-mix(in_oklab,var(--color-tclin)_18%,transparent)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--color-tclin)]">
                                  approved
                                </span>
                              )}
                              {c.isApprovedDrug && (
                                <span className="mt-0.5 block text-[10px] text-[var(--color-ink-faint)]">
                                  approved per{" "}
                                  {c.approvalRefs.length
                                    ? c.approvalRefs.map((a, k) => (
                                        <span key={`${a.source}-${a.id}`}>
                                          {k ? ", " : ""}
                                          <a
                                            href={a.url}
                                            target="_blank"
                                            rel="noopener noreferrer"
                                            className="text-[var(--color-helix)] hover:underline"
                                          >
                                            {a.source === "GtoPdb" ? `GtoPdb ligand ${a.id}` : `ChEMBL ${a.id} (${a.basis})`}
                                          </a>
                                        </span>
                                      ))
                                    : "a source not recorded in this release"}
                                </span>
                              )}
                              {c.isEndogenous && (
                                <span className="ml-1.5 text-[10px] text-[var(--color-ink-faint)]">
                                  endogenous
                                </span>
                              )}
                            </td>
                            <td rowSpan={c.records.length} className="px-3 py-2 align-top">
                              <ActionCell compound={c} />
                            </td>
                          </>
                        )}
                        <td className="px-3 py-2 align-top text-xs text-[var(--color-ink-muted)]">
                          <span className="text-[var(--color-ink)]">{r.assayType}</span>
                          <StateBadge state={r.receptorState} />
                          {(r.receptorStates?.length ?? 0) > 1 && (
                            <span className="ml-1.5 text-[10px] text-[var(--color-ink-faint)]">
                              measurements at both states; open n to see each
                            </span>
                          )}
                          {r.assayDescription && (
                            <span
                              className="mt-0.5 block truncate text-[11px] text-[var(--color-ink-faint)]"
                              title={r.assayDescription}
                            >
                              {r.assayDescription}
                            </span>
                          )}
                        </td>
                        <td className="numeric px-3 py-2 text-right align-top text-[var(--color-ink)]">
                          {r.valueNm == null ? (
                            <span className="text-xs text-[var(--color-ink-faint)]">no value</span>
                          ) : (
                            <>
                              {r.relation && r.relation !== "=" ? r.relation : ""}
                              {formatAffinity(r.valueNm)}
                            </>
                          )}
                          {(r.nMeasurements ?? 0) > 1 && (
                            <button
                              onClick={() => setOpen(open === r._id ? null : r._id ?? null)}
                              className="mt-0.5 block w-full text-right text-[11px] text-[var(--color-helix)] hover:underline"
                              title="List the measurements behind this value"
                            >
                              n = {r.nMeasurements}
                              {r.pMin != null && r.pMax != null && r.pMin !== r.pMax
                                ? ` · p ${r.pMin.toFixed(2)}–${r.pMax.toFixed(2)}`
                                : ""}
                            </button>
                          )}
                        </td>
                        <td className="px-3 py-2 align-top text-xs text-[var(--color-ink-muted)]">
                          <SpeciesCell species={r.species} stated={r.speciesStated} inText={r.speciesInText} />
                        </td>
                        <td className="px-3 py-2 align-top text-xs">
                          <RecordReference record={r} />
                        </td>
                        <td className="px-3 py-2 align-top text-xs">
                          <SourceRecordLink record={r} />
                        </td>
                      </tr>
                      {open === r._id && r._id && (
                        <tr className="border-b border-[var(--color-line)]/40 bg-[var(--color-surface-2)]">
                          <td colSpan={7} className="px-3 py-3">
                            <MeasurementDetail recordId={r._id} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </Fragment>
              ))}
              {pageRows.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-sm text-[var(--color-ink-faint)]">
                    No compounds match these filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-line)] px-4 py-3 text-xs text-[var(--color-ink-muted)]">
          <span>
            {filtered.length === 0
              ? "No results"
              : showAll
                ? `Showing all ${filtered.length.toLocaleString()} compounds`
                : `Showing ${pageStart + 1}–${Math.min(pageStart + PAGE_SIZE, filtered.length)} of ${filtered.length.toLocaleString()} compounds`}
            {filtersActive && filtered.length !== compounds.length && (
              <span className="text-[var(--color-ink-faint)]">
                {" "}
                (filtered from {compounds.length.toLocaleString()})
              </span>
            )}
          </span>
          <div className="flex items-center gap-2">
            {filtered.length > PAGE_SIZE && (
              <PageButton onClick={() => setShowAll(!showAll)}>
                {showAll ? "Show pages" : "Show all"}
              </PageButton>
            )}
            {pageCount > 1 && (
              <>
                <PageButton disabled={currentPage <= 1} onClick={() => setPage(currentPage - 1)}>
                  Previous
                </PageButton>
                <span className="whitespace-nowrap">
                  Page {currentPage} of {pageCount}
                </span>
                <PageButton
                  disabled={currentPage >= pageCount}
                  onClick={() => setPage(currentPage + 1)}
                >
                  Next
                </PageButton>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function ActionCell({ compound: c }: { compound: Compound }) {
  const color = ACTION_COLOR[c.action] ?? "var(--color-ink-muted)";
  const others = (c.actionsAll ?? []).filter((a) => a.action !== c.action);
  return (
    <div className="text-xs">
      <span className="inline-flex items-center gap-1.5" style={{ color }}>
        <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: color }} />
        {c.action}
      </span>
      {c.actionSource && (
        <span className="block text-[11px] text-[var(--color-ink-faint)]">{c.actionSource}</span>
      )}
      {c.actionConflict && others.length > 0 && (
        <span
          className="mt-0.5 block text-[11px] text-[var(--color-ink-faint)]"
          title="Sources disagree; the action shown follows the precedence GtoPdb, ChEMBL mechanism, ChEMBL activity."
        >
          also: {others.map((a) => `${a.action} (${a.source})`).join("; ")}
        </span>
      )}
    </div>
  );
}

function PageButton({
  disabled,
  onClick,
  children,
}: {
  disabled?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className="rounded-md border border-[var(--color-line)] px-2.5 py-1 text-xs transition-colors enabled:hover:border-[var(--color-line-bright)] enabled:hover:text-[var(--color-ink)] disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
    </button>
  );
}

function Chip({
  active,
  color,
  onClick,
  children,
}: {
  active: boolean;
  color?: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className="rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors"
      style={{
        borderColor: active ? color ?? "var(--color-helix)" : "var(--color-line)",
        background: active
          ? `color-mix(in oklab, ${color ?? "var(--color-helix)"} 16%, transparent)`
          : "transparent",
        color: active ? color ?? "var(--color-helix)" : "var(--color-ink-muted)",
      }}
    >
      {children}
    </button>
  );
}
