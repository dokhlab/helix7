import type { CouplingEvidence, CouplingRef, GProteinCoupling } from "@/lib/types";
import { SectionTitle } from "@/components/ui";
import { SourceNote, SRC } from "@/components/SourceNote";

const link = "text-[var(--color-helix)] hover:underline";

function Refs({ refs }: { refs: CouplingRef[] }) {
  if (!refs.length) return null;
  return (
    <>
      {refs.map((r, i) => (
        <span key={r.url}>
          {i ? "; " : ""}
          <a href={r.url} target="_blank" rel="noopener noreferrer" className={link}>
            {r.label}
            {r.pmid ? ` (PMID ${r.pmid})` : ""}
          </a>
        </span>
      ))}
    </>
  );
}

/** Families of one laboratory row in rank order, then the families tested without coupling. */
function ranked(e: CouplingEvidence): { coupled: string; none: string } {
  const coupled = Object.entries(e.ranks)
    .filter(([, rank]) => rank > 0)
    .sort((a, b) => a[1] - b[1])
    .map(([family, rank]) => `${rank}. ${family}`)
    .join("  ");
  const none = Object.entries(e.ranks)
    .filter(([, rank]) => rank === 0)
    .map(([family]) => family)
    .join(", ");
  return { coupled, none };
}

/**
 * G-protein coupling exactly as GproteinDb lists it: the Guide to PHARMACOLOGY
 * annotation (primary and secondary transducers) and one row per laboratory
 * dataset. Helix7 adds no assignment of its own.
 */
export function CouplingPanel({
  gene,
  coupling,
  evidence,
}: {
  gene: string;
  coupling: GProteinCoupling[];
  evidence: CouplingEvidence[];
}) {
  const target = coupling[0];
  const papers = target?.refs ?? [];
  return (
    <div className="panel p-5">
      <SectionTitle eyebrow="Signaling" title="G-protein coupling" />
      {coupling.length ? (
        <>
          <p className="mb-2.5 text-xs text-[var(--color-ink-faint)]">
            Transducers annotated by the Guide to PHARMACOLOGY (
            <a href={target.sourceUrl} target="_blank" rel="noopener noreferrer" className={link}>
              {target.sourceId ? `GtoPdb target ${target.sourceId}` : "GtoPdb"}
            </a>
            ), as listed by GproteinDb:
          </p>
          <div className="flex flex-wrap gap-2">
            {coupling.map((g) => (
              <span
                key={g.family}
                className="rounded-lg border border-[var(--color-line)] bg-[var(--color-surface-2)] px-3 py-1.5 text-sm"
              >
                {g.family}
                <span
                  className={`ml-1.5 text-[10px] ${g.primary ? "text-[var(--color-helix)]" : "text-[var(--color-ink-faint)]"}`}
                >
                  {g.primary ? "primary" : "secondary"}
                </span>
              </span>
            ))}
          </div>
          {papers.length ? (
            <p className="mt-2 text-xs leading-relaxed text-[var(--color-ink-faint)]">
              Papers GproteinDb lists for this annotation: <Refs refs={papers} />
            </p>
          ) : null}
        </>
      ) : (
        <p className="text-sm leading-relaxed text-[var(--color-ink-muted)]">
          GproteinDb lists no Guide to PHARMACOLOGY transducer annotation for {gene}
          {evidence.length ? "; the laboratory datasets below are the available coupling data." : ", and no laboratory coupling dataset."}
        </p>
      )}

      {evidence.length ? (
        <div className="mt-4">
          <p className="mono-label mb-2">
            {evidence.length} laboratory dataset {evidence.length === 1 ? "row" : "rows"}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-[var(--color-line)] text-left text-[var(--color-ink-faint)]">
                  <th className="py-1.5 pr-3 font-medium">Laboratory, biosensor</th>
                  <th className="py-1.5 pr-3 font-medium">Ligand</th>
                  <th className="py-1.5 pr-3 font-medium">Families by rank</th>
                  <th className="py-1.5 pr-3 font-medium">Tested, no coupling</th>
                  <th className="py-1.5 font-medium">Paper</th>
                </tr>
              </thead>
              <tbody>
                {evidence.map((e, i) => {
                  const r = ranked(e);
                  return (
                    <tr key={`${e.dataset}-${i}`} className="border-b border-[var(--color-line)] align-top last:border-0">
                      <td className="py-1.5 pr-3 text-[var(--color-ink)]">
                        {e.lab}, {e.biosensor}
                      </td>
                      <td className="py-1.5 pr-3 text-[var(--color-ink-muted)]">{e.ligand}</td>
                      <td className="numeric py-1.5 pr-3 text-[var(--color-ink)]">{r.coupled || "none"}</td>
                      <td className="py-1.5 pr-3 text-[var(--color-ink-muted)]">{r.none || "—"}</td>
                      <td className="py-1.5 text-[var(--color-ink-muted)]">
                        {e.refs.length ? <Refs refs={e.refs} /> : "not listed by GproteinDb"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-[var(--color-ink-faint)]">
            Rank 1 is the family with the strongest response in that experiment, by the parameter GproteinDb
            reports for the dataset. Ranks from different datasets are not on one scale.
          </p>
        </div>
      ) : null}

      <SourceNote
        items={[
          {
            what: "Coupling annotation and dataset rows",
            ...SRC.gproteindb,
            rule: "copied row by row; Helix7 assigns no transducer itself",
          },
        ]}
      />
    </div>
  );
}
