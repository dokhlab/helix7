import Link from "next/link";
import { notFound } from "next/navigation";
import { ExternalLink } from "lucide-react";
import { getBioactivities, getReceptor, getResidues, getVariants } from "@/lib/data";
import { CLASS_LABEL } from "@/lib/constants";
import { ClassBadge, TdlBadge, SectionTitle, EmptyNote, OrphanBadge, ProvenanceStrip } from "@/components/ui";
import { ScoreGauge } from "@/components/ScoreGauge";
import { ExpressionPanel } from "@/components/ExpressionPanel";
import { StructureViewer } from "@/components/StructureViewer";
import { SequencePanel } from "@/components/SequencePanel";
import { PharmacologyPanel } from "@/components/PharmacologyPanel";
import { Tabs, type Tab } from "@/components/Tabs";
import { DiseasePanel } from "@/components/DiseasePanel";
import { ReferenceList } from "@/components/ReferenceList";
import { CouplingPanel } from "@/components/CouplingPanel";
import { SourceNote, SRC } from "@/components/SourceNote";

export const dynamic = "force-dynamic";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const r = await getReceptor(id);
  if (!r) return { title: "Receptor not found" };
  return {
    title: `${r.gene} · ${r.name}`,
    description: `${r.name} (${r.gene}) — Class ${r.classification.classCode} GPCR. Structure, pharmacology, expression, and disease associations.`,
  };
}

export default async function ReceptorPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ structure?: string | string[] }>;
}) {
  const { id } = await params;
  const receptor = await getReceptor(id);
  if (!receptor) notFound();

  const { records, total, totalCompounds } = await getBioactivities(receptor._id);
  const variants = await getVariants(receptor._id);
  // A missing table or row means "not loaded"; the panel and the viewer say so.
  const residueTable = await getResidues(receptor._id).catch(() => null);
  const c = receptor.classification;
  // ?structure=6CM4 shows that entry of this receptor; ?structure=alphafold shows the model.
  const wanted = [(await searchParams).structure].flat()[0]?.toUpperCase();
  const requested = wanted ? receptor.structures?.find((s) => s.pdbId.toUpperCase() === wanted) : undefined;
  const forceModel = wanted === "ALPHAFOLD" && !!receptor.alphafoldUrl;
  const bestStructure = forceModel ? undefined : requested ?? receptor.structures?.[0];

  const tabs: Tab[] = [
    {
      id: "overview",
      label: "Overview",
      content: <OverviewTab receptor={receptor} />,
    },
    {
      id: "structure",
      label: "Structure",
      count: receptor.structureCount || undefined,
      content: (
        <div className="space-y-6">
        <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
          <div>
            <StructureViewer
              pdbId={bestStructure?.pdbId}
              alphafoldUrl={receptor.alphafoldUrl}
              gene={receptor.gene}
              ligands={bestStructure?.ligands}
              residues={residueTable?.residues}
              preferredChain={bestStructure?.preferredChain}
            />
            <p className="mt-2 text-xs text-[var(--color-ink-faint)]">
              {requested
                ? `Showing experimental structure ${requested.pdbId}.`
                : forceModel
                  ? `Showing the AlphaFold predicted model.`
                  : bestStructure
                    ? `Showing best-resolution experimental structure. AlphaFold model available as fallback.`
                    : `No experimental structure solved. The viewer shows the AlphaFold predicted model when AlphaFold DB holds one for this protein.`}
            </p>
          </div>
          <div>
            <SectionTitle
              eyebrow="Experimental structures"
              title={`${receptor.structureCount} annotated by GPCRdb`}
            />
            {receptor.engineeredStructureCount ? (
              <p className="mb-2 text-xs leading-relaxed text-[var(--color-ink-faint)]">
                {receptor.engineeredStructureCount} further{" "}
                {receptor.engineeredStructureCount === 1 ? "entry is an" : "entries are"} engineered consensus{" "}
                {receptor.engineeredStructureCount === 1 ? "receptor" : "receptors"} that GPCRdb files under{" "}
                {receptor.gene}. {receptor.engineeredStructureCount === 1 ? "It is" : "They are"} listed below, marked,
                and not counted: a consensus construct is not a structure of the native protein.
              </p>
            ) : null}
            {receptor.structures?.length ? (
              <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
                {receptor.structures.map((s) => (
                  <a
                    key={s.pdbId}
                    href={`https://www.rcsb.org/structure/${s.pdbId}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="panel panel-hover flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm"
                  >
                    <span className="numeric font-semibold text-[var(--color-helix)]">
                      {s.pdbId}
                    </span>
                    <span className="text-xs text-[var(--color-ink-muted)]">
                      {s.method} · {s.resolutionA ? `${s.resolutionA} Å` : "—"}
                    </span>
                    {s.state && (
                      <span className="ml-auto rounded bg-[var(--color-surface-3)] px-1.5 py-0.5 text-[10px] text-[var(--color-ink-muted)]">
                        {s.state}
                      </span>
                    )}
                    {s.rcsbClass && (
                      <span
                        className="basis-full text-[11px] leading-snug text-[var(--color-ink-faint)]"
                        title={s.rcsbNote}
                      >
                        {s.nativeReceptor === false ? "Not counted: " : ""}
                        {s.rcsbClass}. {s.rcsbNote}.
                      </span>
                    )}
                  </a>
                ))}
              </div>
            ) : (
              <EmptyNote>GPCRdb lists no experimental structure of the human receptor.</EmptyNote>
            )}
            {receptor.otherPdbEntries?.length ? (
              <div className="mt-4">
                <p className="mono-label mb-2">
                  {receptor.otherPdbEntries.length} further PDB{" "}
                  {receptor.otherPdbEntries.length === 1 ? "entry" : "entries"} mapped to{" "}
                  {receptor.uniprot} at RCSB
                </p>
                <p className="mb-2 text-xs leading-relaxed text-[var(--color-ink-faint)]">
                  RCSB maps these entries to this UniProt accession, and GPCRdb does not list them
                  (entries newer than GPCRdb&apos;s release, and fragments or peptides of the receptor
                  in complex with another protein). They are not counted in the structure total.
                </p>
                <div className="space-y-1.5">
                  {receptor.otherPdbEntries.map((s) => (
                    <a
                      key={s.pdbId}
                      href={`https://www.rcsb.org/structure/${s.pdbId}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="panel panel-hover flex items-baseline gap-3 px-3 py-2 text-xs"
                      title={s.title}
                    >
                      <span className="numeric font-semibold text-[var(--color-helix)]">{s.pdbId}</span>
                      <span className="min-w-0 flex-1 truncate text-[var(--color-ink-muted)]">{s.title}</span>
                      <span className="shrink-0 text-[var(--color-ink-faint)]">{s.releaseDate}</span>
                    </a>
                  ))}
                </div>
              </div>
            ) : null}
            <SourceNote
              items={[
                { what: "Structure list, method, resolution and state", ...SRC.gpcrdb },
                {
                  what: "Check of each entry and further entries",
                  ...SRC.rcsb,
                  rule: "entries RCSB maps to this accession; a GPCRdb entry RCSB does not map carries the reason",
                },
              ]}
            />
          </div>
        </div>
        <SequencePanel
          table={residueTable}
          entryName={receptor.entryName}
          gene={receptor.gene}
          uniprotSequence={receptor.sequence}
        />
        </div>
      ),
    },
    {
      id: "expression",
      label: "Expression",
      content: receptor.expression?.length ? (
        <div className="panel p-5">
          <SectionTitle
            eyebrow="Human Protein Atlas"
            title="Body distribution"
          />
          <ExpressionPanel
            expression={receptor.expression}
            singleCell={receptor.singleCell ?? []}
          />
          <SourceNote
            items={[
              { what: "Tissue RNA (consensus nTPM) and single-cell RNA", ...SRC.hpa },
            ]}
          />
        </div>
      ) : (
        <EmptyNote>No tissue expression data available for {receptor.gene}.</EmptyNote>
      ),
    },
    {
      id: "pharmacology",
      label: "Pharmacology",
      count: totalCompounds || undefined,
      content: total ? (
        <div>
          <PharmacologyPanel records={records} receptorId={receptor._id} totalCompounds={totalCompounds} />
          <SourceNote
            items={[
              { what: "Measurements and actions", ...SRC.gtopdb },
              { what: "measurements, mechanisms and approval phase", ...SRC.chembl },
              { what: "measurements from other depositors", ...SRC.pubchem },
              {
                what: "Record and compound counts",
                ...SRC.helix7,
                rule: "one record per receptor, compound and assay type after the merge; each row names its own source record",
              },
            ]}
          />
        </div>
      ) : (
        <EmptyNote>
          No ligand interaction data — common for sensory and orphan receptors.
        </EmptyNote>
      ),
    },
    {
      id: "disease",
      label: "Disease & variants",
      count: receptor.diseases?.length || undefined,
      content: (
        <div>
          <DiseasePanel receptor={receptor} variants={variants} />
          <SourceNote
            items={[
              { what: "Disease associations and scores", ...SRC.opentargets },
              { what: "Variants, classification and review status", ...SRC.clinvar },
              { what: "Allele frequencies", ...SRC.gnomad },
            ]}
          />
        </div>
      ),
    },
    {
      id: "references",
      label: "References",
      count: receptor.referenceCount ?? (receptor.keyReferences?.length || undefined),
      content: (
        <div>
          <ReferenceList
            references={receptor.keyReferences ?? []}
            total={receptor.referenceCount ?? receptor.keyReferences?.length ?? 0}
            gene={receptor.gene}
          />
          <SourceNote
            items={[
              {
                what: "Papers and the number of records citing each",
                ...SRC.pubmed,
                rule: "PubMed ids cited by this receptor's records, each checked against PubMed",
              },
            ]}
          />
        </div>
      ),
    },
  ];

  return (
    <div className="mx-auto max-w-[1400px] px-5 py-8">
      {/* Breadcrumb + header */}
      <div className="mb-2 flex items-center gap-2 text-xs text-[var(--color-ink-faint)]">
        <Link href="/browse" className="hover:text-[var(--color-ink-muted)]">
          Browse
        </Link>
        <span>/</span>
        <Link
          href={`/browse?class=${c.classCode}`}
          className="hover:text-[var(--color-ink-muted)]"
        >
          Class {c.classCode}
        </Link>
        <span>/</span>
        <span className="text-[var(--color-ink-muted)]">{receptor.gene}</span>
      </div>

      <div className="flex flex-wrap items-start justify-between gap-4" data-block>
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-3xl font-bold tracking-tight">{receptor.gene}</h1>
            <ClassBadge code={c.classCode} />
            <TdlBadge tdl={receptor.devInterest?.tdl} />
            {receptor.isOrphan && <OrphanBadge />}
          </div>
          <p
            className="mt-1 text-lg text-[var(--color-ink-muted)]"
            dangerouslySetInnerHTML={{ __html: receptor.nameHtml || receptor.name }}
          />
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[var(--color-ink-faint)]">
            <span>{CLASS_LABEL[c.classCode]}</span>
            {c.family && <span>· {c.family}</span>}
            <span>· {receptor.seqLength} aa</span>
          </div>
          <SourceNote
            className="!mt-1.5"
            items={[
              { what: "Name, class, family and sequence length", ...SRC.gpcrdb },
              {
                what: "Development level",
                ...SRC.helix7,
                href: "/docs#score",
                rule: "Tclin with an approved drug; else Tchem with a record at 1 µM or stronger; else Tbio with any disease association or expression data; else Tdark",
              },
            ]}
          />
        </div>

        <div className="flex flex-wrap gap-2">
          <ExtLink href={`https://www.uniprot.org/uniprotkb/${receptor.uniprot}`}>
            UniProt {receptor.uniprot}
          </ExtLink>
          <ExtLink href={`https://gpcrdb.org/protein/${receptor.entryName}/`}>
            GPCRdb
          </ExtLink>
          {receptor.ensemblId && (
            <ExtLink
              href={`https://platform.opentargets.org/target/${receptor.ensemblId}`}
            >
              Open Targets
            </ExtLink>
          )}
        </div>
      </div>

      <div className="mt-8">
        <Tabs tabs={tabs} initial={requested || forceModel ? "structure" : undefined} />
      </div>

      <ProvenanceStrip provenance={receptor.provenance ?? []} />
    </div>
  );
}

function OverviewTab({
  receptor,
}: {
  receptor: Awaited<ReturnType<typeof getReceptor>>;
}) {
  if (!receptor) return null;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
      {receptor.devInterest && (
        <ScoreGauge dev={receptor.devInterest}>
          <SourceNote
            items={[
              {
                what: "Score and its five components",
                ...SRC.helix7,
                href: "/docs#score",
                rule: "weighted sum of five signals scaled to 0-1 over all receptors: log10(1 + count) for literature, ligands, approved drugs and structures, and the highest disease association score; the weights are printed beside each bar",
              },
              { what: "literature count", ...SRC.pubmedCounts },
              { what: "structures", ...SRC.gpcrdb },
              { what: "disease evidence", ...SRC.opentargets },
              { what: "ligands and approved drugs", name: "the Pharmacology tab", href: "#pharmacology" },
            ]}
          />
        </ScoreGauge>
      )}

      <div className="space-y-4">
        <CouplingPanel
          gene={receptor.gene}
          coupling={receptor.gProteinCoupling ?? []}
          evidence={receptor.couplingEvidence ?? []}
        />

        <div className="panel p-5">
          <SectionTitle eyebrow="At a glance" title="Key facts" />
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
            <Fact label="Structures" value={receptor.structureCount} />
            <Fact label="Distinct ligands" value={receptor.ligandCount ?? 0} />
            <Fact label="Approved drugs" value={receptor.approvedDrugCount ?? 0} />
            <Fact label="Disease links" value={receptor.diseaseCount ?? 0} />
            <Fact
              label="Organ systems"
              value={receptor.organSystems?.length ?? 0}
            />
            <Fact
              label="Citations"
              value={receptor.devInterest?.raw.citationCount.toLocaleString() ?? "—"}
            />
          </dl>
          <SourceNote
            items={[
              { what: "Structures", ...SRC.gpcrdb },
              {
                what: "Distinct ligands and approved drugs",
                ...SRC.helix7,
                rule: "counted over this receptor's merged records from GtoPdb, ChEMBL and PubChem; a drug counts when GtoPdb marks it approved and lists the interaction, or ChEMBL lists it as an approved drug's mechanism",
              },
              { what: "Disease links", ...SRC.opentargets },
              { what: "Organ systems", ...SRC.hpa, rule: "organ systems of the tissues at 1 nTPM or more" },
              { what: "Citations", ...SRC.pubmedCounts, rule: "papers found by the gene query on the day read" },
            ]}
          />
          {receptor.organSystems?.length ? (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {receptor.organSystems.map((s) => (
                <span
                  key={s}
                  className="rounded-md bg-[var(--color-surface-2)] px-2 py-0.5 text-xs text-[var(--color-ink-muted)]"
                >
                  {s}
                </span>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="mono-label">{label}</dt>
      <dd className="numeric mt-0.5 text-lg font-semibold text-[var(--color-ink)]">
        {value}
      </dd>
    </div>
  );
}

function ExtLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-line)] px-3 py-1.5 text-xs text-[var(--color-ink-muted)] transition-colors hover:border-[var(--color-line-bright)] hover:text-[var(--color-ink)]"
    >
      {children}
      <ExternalLink size={12} />
    </a>
  );
}
