import Link from "next/link";
import { getManifest } from "@/lib/api/db";

/**
 * Where a block's numbers come from. Every block that shows a number carries
 * one of these: the quantity, the database it was read from (with the version
 * the loaded release recorded for it), and the Helix7 release.
 *
 * `sources` names keys of the release manifest's `sources` (for the version)
 * and gives the public address of the source.
 */
export interface NumberSource {
  /** What the number is, e.g. "Structure count". */
  what: string;
  /** Name shown, e.g. "GPCRdb". */
  name: string;
  href: string;
  /** Key in the manifest's `sources`, when the release records a version for it. */
  manifestKey?: string;
  /** How Helix7 derives the number from the source, when it is not a plain copy. */
  rule?: string;
}

export const SRC = {
  gpcrdb: { name: "GPCRdb", href: "https://gpcrdb.org", manifestKey: "GPCRdb" },
  uniprot: { name: "UniProtKB", href: "https://www.uniprot.org", manifestKey: "UniProtKB" },
  rcsb: { name: "RCSB PDB", href: "https://www.rcsb.org", manifestKey: "RCSB PDB" },
  gtopdb: { name: "Guide to PHARMACOLOGY", href: "https://www.guidetopharmacology.org", manifestKey: "GtoPdb" },
  chembl: { name: "ChEMBL", href: "https://www.ebi.ac.uk/chembl", manifestKey: "ChEMBL" },
  pubchem: { name: "PubChem", href: "https://pubchem.ncbi.nlm.nih.gov", manifestKey: "PubChem" },
  hpa: { name: "Human Protein Atlas", href: "https://www.proteinatlas.org", manifestKey: "Human Protein Atlas" },
  opentargets: { name: "Open Targets Platform", href: "https://platform.opentargets.org", manifestKey: "Open Targets Platform" },
  clinvar: { name: "ClinVar", href: "https://www.ncbi.nlm.nih.gov/clinvar", manifestKey: "ClinVar" },
  gnomad: { name: "gnomAD", href: "https://gnomad.broadinstitute.org", manifestKey: "gnomAD" },
  pubmed: { name: "PubMed", href: "https://pubmed.ncbi.nlm.nih.gov", manifestKey: "PubMed" },
  pubmedCounts: { name: "PubMed", href: "https://pubmed.ncbi.nlm.nih.gov", manifestKey: "PubMed literature counts" },
  gproteindb: { name: "GproteinDb", href: "https://gproteindb.org/signprot/couplings", manifestKey: "GproteinDb" },
  helix7: { name: "Helix7 method", href: "/docs" },
} as const;

function versionText(v: Record<string, unknown> | undefined): string | null {
  if (!v) return null;
  const version = typeof v.version === "string" ? v.version : null;
  const retrieved = typeof v.retrievedAt === "string" ? v.retrievedAt.slice(0, 10) : null;
  // A source with no release number is identified by the day it was read.
  const numbered = version && !/^(live|not )/i.test(version);
  if (numbered && retrieved) return `${version}, read ${retrieved}`;
  if (numbered) return version;
  return retrieved ? `read ${retrieved}` : null;
}

export async function SourceNote({ items, className = "" }: { items: NumberSource[]; className?: string }) {
  let manifest: Awaited<ReturnType<typeof getManifest>> = null;
  try {
    manifest = await getManifest();
  } catch {
    manifest = null;
  }
  const sources = (manifest?.sources ?? {}) as Record<string, Record<string, unknown>>;
  const release = manifest?.release?.id ?? null;
  return (
    <p
      data-source-note
      className={`mt-3 text-[11px] leading-relaxed text-[var(--color-ink-faint)] ${className}`}
    >
      <span className="font-semibold">Sources.</span>{" "}
      {items.map((it, i) => {
        const version = it.manifestKey ? versionText(sources[it.manifestKey]) : null;
        const external = it.href.startsWith("http");
        return (
          <span key={`${it.what}-${i}`}>
            {it.what}:{" "}
            <a
              href={it.href}
              {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
              className="text-[var(--color-helix)] hover:underline"
            >
              {it.name}
            </a>
            {version ? ` (${version})` : ""}
            {it.rule ? `, ${it.rule}` : ""}
            {i < items.length - 1 ? "; " : ". "}
          </span>
        );
      })}
      {release ? (
        <>
          Helix7 release{" "}
          <Link href={`/releases#release-${release}`} className="text-[var(--color-helix)] hover:underline">
            {release}
          </Link>
          .
        </>
      ) : (
        "Helix7 release not recorded in the loaded database."
      )}
    </p>
  );
}
