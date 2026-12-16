"use client";

import { useEffect, useState } from "react";
import { formatAffinity } from "@/lib/constants";
import type { Bioactivity, Measurement } from "@/lib/types";

const link = "text-[var(--color-helix)] hover:underline";
const faint = "text-[var(--color-ink-faint)]";

function ext(href: string, label: string, title?: string) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={link} title={title}>
      {label}
    </a>
  );
}

/** Patent ids arrive as "US-20040213816-A1"; Google Patents takes them without hyphens. */
function patentUrl(id: string): string {
  return `https://patents.google.com/patent/${id.replace(/-/g, "")}`;
}

function Reference({
  pmids,
  doi,
  patent,
}: {
  pmids?: string[] | null;
  doi?: string | null;
  patent?: string | null;
}) {
  if (pmids?.length) {
    return (
      <>
        {pmids.map((p, i) => (
          <span key={p}>
            {i > 0 ? ", " : ""}
            {ext(`https://pubmed.ncbi.nlm.nih.gov/${p}/`, `PMID ${p}`)}
          </span>
        ))}
      </>
    );
  }
  if (doi) return ext(`https://doi.org/${doi}`, `doi:${doi}`);
  if (patent) return ext(patentUrl(patent), `Patent ${patent}`);
  return (
    <span className={faint} title="No publication is attached to this record in its source; the source record identifier is the reference.">
      source record only
    </span>
  );
}

/** Publication, DOI or patent behind a record; otherwise says the source record is the reference. */
export function RecordReference({ record: r }: { record: Bioactivity }) {
  return (
    <span className="break-words">
      <Reference
        pmids={r.referencePmids?.length ? r.referencePmids : r.referencePmid ? [r.referencePmid] : []}
        doi={r.referenceDoi}
        patent={r.referencePatent}
      />
      {r.referenceYear ? <span className={faint}> · {r.referenceYear}</span> : null}
      {r.referenceIsReview ? (
        <span className={faint} title="PubMed types this paper as a review: the value is a secondary report of a measurement made elsewhere.">
          {" "}
          · review
        </span>
      ) : null}
    </span>
  );
}

/**
 * Receptor species of a record or measurement. The species is printed as the
 * assay's own statement only when the source states it; otherwise the cell says
 * that the assay does not state it and where the human label comes from.
 */
export function SpeciesCell({
  species,
  stated,
  inText,
}: {
  species?: string | null;
  stated?: boolean;
  inText?: string | null;
}) {
  if (!species) return <span className={faint}>not stated</span>;
  if (stated !== false) return <i>{species}</i>;
  return (
    <span>
      <span className={faint}>not stated by the assay</span>
      {inText ? <span className={faint}> (its text names {inText})</span> : null}
      <span className={`block text-[11px] ${faint}`}>
        <i>{species}</i> by the source&apos;s target assignment
      </span>
    </span>
  );
}

/** The affinity state of the receptor, shown only when the assay words it. */
export function StateBadge({ state }: { state?: string | null }) {
  if (!state) return null;
  return (
    <span
      className="ml-1.5 rounded bg-[var(--color-surface-3)] px-1.5 py-0.5 text-[10px] text-[var(--color-ink-muted)]"
      title="Stated in the assay description of the source record"
    >
      {state}
    </span>
  );
}

/** Source database and the identifier of the record the value was taken from. */
export function SourceRecordLink({ record: r }: { record: Bioactivity }) {
  const label = r.sourceRecordId ?? r.source;
  const others = (r.sources ?? []).filter((s) => s !== r.source);
  return (
    <span className="break-words">
      {r.sourceUrl ? ext(r.sourceUrl, label) : <span>{label}</span>}
      {others.length > 0 && <span className={`block text-[11px] ${faint}`}>also in {others.join(", ")}</span>}
    </span>
  );
}

function measurementUrl(m: Measurement): string | null {
  const id = m.id.split(":")[1];
  if (m.source === "ChEMBL" && id) return `https://www.ebi.ac.uk/chembl/api/data/activity/${id}.json`;
  if (m.source === "PubChem" && m.assayId) return `https://pubchem.ncbi.nlm.nih.gov/bioassay/${m.assayId.replace(/\D/g, "")}`;
  return null;
}

/** Every measurement behind one record, fetched when the row is opened. */
export function MeasurementDetail({ recordId }: { recordId: string }) {
  const [record, setRecord] = useState<Bioactivity | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setRecord(null);
    setError(null);
    fetch(`/api/record-detail/${recordId}`)
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
      .then((data) => live && setRecord(data))
      .catch((e) => live && setError(String(e.message ?? e)));
    return () => {
      live = false;
    };
  }, [recordId]);

  if (error) return <p className={`text-xs ${faint}`}>Could not load the measurements ({error}).</p>;
  if (!record) return <p className={`text-xs ${faint}`}>Loading measurements…</p>;
  const rows = record.measurements ?? [];
  const total = record.nMeasurements ?? rows.length;
  return (
    <div className="text-xs">
      <p className={`mb-2 ${faint}`}>
        {total} measurement{total === 1 ? "" : "s"} from {record.nDocuments ?? "?"} document
        {record.nDocuments === 1 ? "" : "s"} for {record.ligandName}, {record.assayType}.
        {rows.length < total ? ` The ${rows.length} most potent are listed; the bulk download holds all.` : ""}
      </p>
      <table className="w-full table-fixed">
        <thead>
          <tr className="text-left">
            {["Value", "−log₁₀ M", "Species", "Reference", "Source record"].map((h) => (
              <th key={h} className="mono-label py-1 pr-3 font-normal">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => {
            const url = measurementUrl(m);
            return (
              <tr key={m.id} className="border-t border-[var(--color-line)]/40">
                <td className="numeric py-1 pr-3">{formatAffinity(m.valueNm)}</td>
                <td className="numeric py-1 pr-3">{m.pValue != null ? m.pValue.toFixed(2) : "—"}</td>
                <td className="py-1 pr-3">
                  <SpeciesCell species={m.species} stated={m.speciesStated} inText={m.speciesInText} />
                  <StateBadge state={m.receptorState} />
                  {m.differsFromOthers && (
                    <span className="mt-0.5 block text-[11px] text-[var(--color-warn,#b45309)]">
                      differs by {Math.abs(m.differsFromOthers.log10).toFixed(1)} log units from{" "}
                      {m.differsFromOthers.otherDocuments} other documents that agree with each other; the unit
                      and the receptor of this value were not verified against the publication
                    </span>
                  )}
                </td>
                <td className="break-words py-1 pr-3">
                  <Reference pmids={m.pmids} doi={m.doi} patent={m.patentId} />
                  {m.year ? <span className={faint}> · {m.year}</span> : null}
                </td>
                <td className="break-words py-1 pr-3">
                  {url ? ext(url, m.id) : m.id}
                  {m.assayId ? <span className={faint}> · {m.assayId}</span> : null}
                  {m.alsoReportedBy?.length ? (
                    <span className={faint}> · same measurement in {m.alsoReportedBy.map((a) => a.id).join(", ")}</span>
                  ) : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
