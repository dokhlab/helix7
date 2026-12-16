import type { KeyReference } from "@/lib/types";
import { EmptyNote } from "./ui";

/**
 * Papers cited by the receptor's displayed pharmacology records, validated
 * against PubMed when the release was built. Ranked by the number of this
 * receptor's records citing the paper, then by year (see etl/s21_references.py).
 */
export function ReferenceList({
  references,
  total,
  gene,
}: {
  references: KeyReference[];
  total: number;
  gene: string;
}) {
  const pubmedAll = `https://pubmed.ncbi.nlm.nih.gov/?term=${encodeURIComponent(gene)}%5BTitle%2FAbstract%5D`;
  if (!references.length) {
    return (
      <EmptyNote>
        No displayed record for {gene} cites a PubMed-indexed paper. Browse the literature on{" "}
        <a href={pubmedAll} target="_blank" rel="noopener noreferrer" className="text-[var(--color-helix)] hover:underline">
          PubMed
        </a>
        .
      </EmptyNote>
    );
  }
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-[var(--color-ink-muted)]">
          {total > references.length
            ? `${references.length} of the ${total.toLocaleString()} papers cited by the pharmacology records on this page, `
            : `${total.toLocaleString()} paper${total === 1 ? "" : "s"} cited by the pharmacology records on this page, `}
          ranked by the number of records citing each paper, then by year.
          {total > references.length ? " The bulk download lists all of them." : ""}
        </p>
        <a href={pubmedAll} target="_blank" rel="noopener noreferrer" className="text-sm text-[var(--color-helix)] hover:underline">
          All {gene} papers on PubMed →
        </a>
      </div>
      <ol className="space-y-2">
        {references.map((ref, i) => (
          <li key={ref.pmid} className="panel flex gap-3 px-4 py-3 text-sm">
            <span className="numeric w-7 shrink-0 text-right text-[var(--color-ink-faint)]">{i + 1}</span>
            <div className="min-w-0">
              <p className="leading-snug text-[var(--color-ink)]">
                {ref.firstAuthor ?? "Author not listed"}
                {(ref.authorCount ?? 0) > 1 ? " et al." : ""} {ref.title || "Title not available"}{" "}
                <span className="text-[var(--color-ink-muted)]">
                  <i>{ref.journal ?? "Journal not listed"}</i>
                  {ref.year ? ` (${ref.year})` : ""}
                </span>
              </p>
              <p className="mt-1 flex flex-wrap gap-x-4 text-xs text-[var(--color-ink-faint)]">
                <a
                  href={`https://pubmed.ncbi.nlm.nih.gov/${ref.pmid}/`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-[var(--color-helix)] hover:underline"
                >
                  PMID {ref.pmid}
                </a>
                {ref.doi && (
                  <a
                    href={`https://doi.org/${ref.doi}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="break-all text-[var(--color-helix)] hover:underline"
                  >
                    doi:{ref.doi}
                  </a>
                )}
                <span>
                  cited by {ref.nRecords} record{ref.nRecords === 1 ? "" : "s"} here
                </span>
                {ref.isReview && <span>review</span>}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
