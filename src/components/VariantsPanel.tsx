"use client";

import { useMemo, useState } from "react";
import type { Variant, VariantSummary } from "@/lib/types";

const GROUPS = [
  "Pathogenic / likely pathogenic",
  "Conflicting",
  "Uncertain significance",
  "Benign / likely benign",
  "Other",
];
const PAGE = 50;

function formatAf(v: Variant): string {
  if (!v.gnomadChecked) return "not queried";
  if (v.gnomadAf == null) return "not in gnomAD";
  return v.gnomadAf === 0 ? "0" : v.gnomadAf.toExponential(2);
}

/**
 * ClinVar variation records for the receptor gene, with the gnomAD allele
 * frequency of the same allele. Classifications are ClinVar's, verbatim.
 */
export function VariantsPanel({
  variants,
  summary,
  gene,
}: {
  variants: Variant[];
  summary?: VariantSummary | null;
  gene: string;
}) {
  const [group, setGroup] = useState<string>(GROUPS[0]);
  const [shown, setShown] = useState(PAGE);
  const counts = useMemo(() => {
    const m = new Map<string, number>();
    for (const v of variants) m.set(v.significanceGroup, (m.get(v.significanceGroup) ?? 0) + 1);
    return m;
  }, [variants]);
  const rows = useMemo(
    () =>
      variants
        .filter((v) => v.significanceGroup === group)
        .sort((a, b) => a.name.localeCompare(b.name)),
    [variants, group],
  );

  if (!variants.length) {
    return (
      <p className="text-sm text-[var(--color-ink-faint)]">
        ClinVar holds no single-gene GRCh38 variation record for {gene} in the release this build used.
      </p>
    );
  }
  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-2">
        {GROUPS.filter((g) => counts.has(g)).map((g) => (
          <button
            key={g}
            onClick={() => {
              setGroup(g);
              setShown(PAGE);
            }}
            className="rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors"
            style={{
              borderColor: group === g ? "var(--color-helix)" : "var(--color-line)",
              color: group === g ? "var(--color-helix)" : "var(--color-ink-muted)",
            }}
          >
            {g} <span className="opacity-60">{counts.get(g)}</span>
          </button>
        ))}
      </div>
      <p className="mb-3 text-xs leading-relaxed text-[var(--color-ink-faint)]">
        {variants.length.toLocaleString()} ClinVar records.{" "}
        {summary?.gnomadQueried
          ? `${summary.withGnomadFrequency.toLocaleString()} of them match an allele in gnomAD v4.1.`
          : "gnomAD was not queried for this gene in this build."}{" "}
        Classification and review status are ClinVar's aggregate values; Helix7 does not reinterpret them.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[760px] table-fixed text-xs">
          <colgroup>
            <col style={{ width: "34%" }} />
            <col style={{ width: "17%" }} />
            <col style={{ width: "25%" }} />
            <col style={{ width: "12%" }} />
            <col style={{ width: "12%" }} />
          </colgroup>
          <thead>
            <tr className="border-b border-[var(--color-line)] text-left">
              {["Variant (ClinVar name)", "Classification", "Condition", "gnomAD AF", "Review status"].map((h) => (
                <th key={h} className="mono-label px-2 py-2 font-normal">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, shown).map((v) => (
              <tr key={v._id} className="border-b border-[var(--color-line)]/40 align-top">
                <td className="break-words px-2 py-1.5">
                  <a
                    href={`https://www.ncbi.nlm.nih.gov/clinvar/variation/${v.variationId}/`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[var(--color-helix)] hover:underline"
                  >
                    {v.name}
                  </a>
                  {v.dbsnp ? <span className="text-[var(--color-ink-faint)]"> · {v.dbsnp}</span> : null}
                </td>
                <td className="px-2 py-1.5 text-[var(--color-ink)]">{v.significance}</td>
                <td className="break-words px-2 py-1.5 text-[var(--color-ink-muted)]">
                  {v.conditions.length ? v.conditions.slice(0, 3).join("; ") : "not provided"}
                  {v.conditions.length > 3 ? ` (+${v.conditions.length - 3})` : ""}
                </td>
                <td className="numeric px-2 py-1.5 text-[var(--color-ink-muted)]">
                  {v.vcf && v.gnomadChecked && v.gnomadAf != null ? (
                    <a
                      href={`https://gnomad.broadinstitute.org/variant/${v.vcf}?dataset=gnomad_r4`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[var(--color-helix)] hover:underline"
                    >
                      {formatAf(v)}
                    </a>
                  ) : (
                    formatAf(v)
                  )}
                </td>
                <td className="px-2 py-1.5 text-[var(--color-ink-faint)]">{v.reviewStatus}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > shown && (
        <div className="mt-3 flex gap-2 text-xs">
          <button
            onClick={() => setShown(shown + PAGE)}
            className="rounded-md border border-[var(--color-line)] px-2.5 py-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
          >
            Show {Math.min(PAGE, rows.length - shown)} more
          </button>
          <button
            onClick={() => setShown(rows.length)}
            className="rounded-md border border-[var(--color-line)] px-2.5 py-1 text-[var(--color-ink-muted)] hover:text-[var(--color-ink)]"
          >
            Show all {rows.length.toLocaleString()}
          </button>
        </div>
      )}
    </div>
  );
}
