import Link from "next/link";
import { getStats } from "@/lib/data";
import { SectionTitle } from "@/components/ui";
import { DocsNav } from "@/components/edu/DocsNav";
import { SOURCES } from "@/lib/sources";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "Documentation",
  description:
    "What Helix7 is, where its data comes from, how disease, ligand, expression, and development-interest data are assembled, and the limits of the resource.",
};

export default async function DocsPage() {
  const stats = await getStats();
  const nf = new Intl.NumberFormat("en-US");

  return (
    <div className="mx-auto max-w-3xl px-5 py-10">
      <DocsNav current="/docs" />
      <div className="mono-label mb-2">Documentation</div>
      <h1 className="text-3xl font-bold tracking-tight">
        About Helix7
      </h1>
      <p className="mt-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)]">
        Helix7 is a high-fidelity atlas of the human{" "}
        <strong className="text-[var(--color-ink)]">GPCRome</strong> — the
        complete set of {stats ? nf.format(stats.receptorCount) : "~800"} human
        G protein-coupled receptors. It brings receptor classification, three-
        dimensional structure, ligand pharmacology, tissue expression, disease
        associations, and a transparent development-interest score into a single,
        cross-linked interface. It is a resource of the{" "}
        <a
          href="https://dokhlab.org"
          target="_blank"
          rel="noopener noreferrer"
          className="text-[var(--color-helix)] hover:underline"
        >
          Dokholyan Laboratory
        </a>
        .
      </p>

      <Toc />

      <Doc id="purpose" title="Purpose">
        <p>
          GPCRs are the largest family of cell-surface receptors and the target
          of roughly a third of all approved drugs. Yet the data needed to reason
          about a given receptor — its structure, what binds it, where it is
          expressed, and what disease it drives — lives in half a dozen
          specialist databases with different identifiers and formats. Helix7
          reconciles those sources on a common receptor spine so that a single
          page answers, for any receptor: <em>what is it, what acts on it, where
          does it act, and why does it matter therapeutically?</em>
        </p>
      </Doc>

      <Doc id="scope" title="What counts as a GPCR here">
        <p>
          Every human receptor in GPCRdb is included —{" "}
          {stats ? nf.format(stats.receptorCount) : "805"} in total, spanning
          classes A (Rhodopsin), B1 (Secretin), B2 (Adhesion), C (Glutamate), F
          (Frizzled), the Taste 2 family, the vomeronasal type 1 receptors, and
          the two odorant classes.{" "}
          {stats?.byClass.find((c) => c.classCode === "Other")?.count ?? "A few"}{" "}
          receptors that GPCRdb files under its class &ldquo;Unclassified&rdquo;
          (orphan receptors it assigns to no class) are kept under that label
          and are not assigned a class by Helix7. Both the
          classic <strong className="text-[var(--color-ink)]">A–F</strong>{" "}
          nomenclature and the{" "}
          <strong className="text-[var(--color-ink)]">GRAFS</strong> grouping are
          stored, and color is used consistently across the site to mean class.
        </p>
        <p>
          Two tiers are treated differently. The{" "}
          {stats ? nf.format(stats.nonOlfactoryCount) : "~400"} non-olfactory
          receptors receive full treatment. The{" "}
          {stats ? nf.format(stats.olfactoryCount) : "~400"} olfactory receptors
          are included for completeness and for the classification tree, but carry sparse
          pharmacology and are hidden from browse by default.
        </p>
      </Doc>

      <Doc id="orphans" title="Orphan receptors">
        <p>
          {stats?.orphanCount ?? "About ninety"} receptors are flagged{" "}
          <span className="rounded bg-[color-mix(in_oklab,var(--color-plasma)_16%,transparent)] px-1.5 py-0.5 text-xs font-semibold text-[var(--color-plasma-bright)]">
            ORPHAN
          </span>
          . These are the receptors that GPCRdb places in its dedicated orphan
          families — receptors for which no endogenous ligand is yet known. They
          are among the most interesting targets precisely because they are
          under-explored, and the browse page has an “Orphans only” filter to
          surface them.
        </p>
      </Doc>

      <Doc id="structure" title="Structure">
        <p>
          The structure count of a receptor is the number of experimental
          structures of the <em>human</em> receptor that GPCRdb has annotated,
          listed with method, resolution and activation state. Every listed
          entry is checked against RCSB PDB when the release is built: it must
          resolve there, and the page says whether RCSB maps it to the
          receptor&rsquo;s UniProt accession. An entry RCSB does not map is
          labeled with what RCSB holds for its receptor chain: a human receptor
          construct deposited without an accession, a chain mapped to another
          accession (a fusion partner or a splice-variant entry), or an
          engineered consensus receptor. A consensus receptor is not the native
          protein, so it is listed and not counted. PDB entries that RCSB maps to the accession and GPCRdb does
          not list (entries newer than GPCRdb&rsquo;s release, and receptor
          fragments or peptides in complex with another protein) are shown in a
          separate list and are not counted. The 3D viewer renders the
          best-resolution structure; when none exists it shows the
          receptor&rsquo;s AlphaFold model. Where GPCRdb provides them, generic
          residue numbers are shown with the sequence.
        </p>
      </Doc>

      <Doc id="ligands" title="Ligands & pharmacology">
        <p>
          Ligand data come from three sources, each read separately and merged
          in one documented step: the <strong>Guide to Pharmacology</strong>{" "}
          (expert-curated interactions), <strong>ChEMBL</strong> (exact values
          with a pChEMBL, assigned to the single human protein target with
          confidence score 9, no mutant receptor, no ChEMBL validity warning or
          duplicate flag; salts are folded into the parent molecule), and{" "}
          <strong>PubChem BioAssay</strong> (active or unspecified outcomes with
          an exact value, excluding assays that ChEMBL or the Guide deposited
          there, which are read from the source instead).
        </p>
        <p>
          <strong>One compound, one row.</strong> Two source entries are the same
          compound when their full InChIKeys are equal, when the Guide names the
          ChEMBL identifier, or when they share a normalized name and do not
          carry different InChIKeys. Compounds with different InChIKeys (salts,
          stereoisomers) are never merged by name.
        </p>
        <p>
          <strong>One record per receptor, compound and assay type.</strong> The
          value shown is a real measurement with its own reference, not an
          average: the Guide&rsquo;s value where it curated one, otherwise the
          measurement at the lower median of the independent measurements (for
          an even count, the lower of the two middle values, so the value shown
          is always one that was measured). The number of measurements and
          their range are shown beside it, and every measurement can be listed.
          A value that many molecules of one assay share is an assay constant
          (for example the radioligand&rsquo;s K<sub>d</sub>), not a measurement
          of those molecules, and is withheld; the rule and the counts are in
          the release manifest.
        </p>
        <p>
          <strong>Action</strong> (
          <ActionSwatch color="var(--color-agonist)">agonist</ActionSwatch>,{" "}
          <ActionSwatch color="var(--color-partial)">partial agonist</ActionSwatch>,{" "}
          <ActionSwatch color="var(--color-antagonist)">antagonist</ActionSwatch>,{" "}
          <ActionSwatch color="var(--color-inverse)">inverse agonist</ActionSwatch>,{" "}
          <ActionSwatch color="var(--color-allosteric)">allosteric modulator</ActionSwatch>
          ) is taken, in this order, from the Guide, from ChEMBL&rsquo;s curated
          drug mechanism for the receptor, or from ChEMBL&rsquo;s action type on
          the activity. It is never inferred from an assay description; a
          compound with none of these is labeled <em>Not annotated</em>, and
          disagreements between sources are shown.
        </p>
        <p>
          <strong>Every value is traceable.</strong> Each record carries the
          species of the receptor as the source states it, the publication (PMID,
          DOI or patent) where the source gives one, and always the identifier of
          the source record it was read from. Every PubMed identifier is checked
          against NCBI when the release is built. A compound is flagged{" "}
          <em>approved</em> when ChEMBL lists it at maximum phase 4 or the Guide
          marks it approved; a receptor&rsquo;s approved-drug count includes only
          approved compounds with a Guide-curated interaction or a ChEMBL drug
          mechanism at that receptor. The current release holds{" "}
          {stats ? nf.format(stats.bioactivityCount) : "—"} records for{" "}
          {stats ? nf.format(stats.ligandCount) : "—"} compounds. The approved
          badge names the source record behind it, the Guide ligand or the
          ChEMBL molecule, with a link.
        </p>
        <p>
          <strong>What the page says when the source does not.</strong> When an
          assay text names an animal and never names human, the species cell
          reads &ldquo;not stated by the assay&rdquo; and gives the animal the
          text names; the human label then rests on the database&rsquo;s target
          assignment alone. The affinity state of the receptor (high-affinity or
          low-affinity state) is shown only where the assay description words
          it. A value outside 10<sup>&minus;6</sup> to 10<sup>9</sup> nM is not a
          concentration that can be measured and is withheld. A value that lies
          about 3 or 6 log units from at least two other documents that agree
          with each other is kept and flagged; a document with ten or more
          such values at one receptor, making up at least half of its
          comparable values there, is withheld at that receptor. Every withheld value is
          listed in a file of the release, and the{" "}
          <Link href="/releases" className="text-[var(--color-helix)] hover:underline">release page</Link>{" "}
          gives the count under each rule.
        </p>
      </Doc>

      <Doc id="signaling" title="G-protein coupling">
        <p>
          Coupling is read from the GproteinDb coupling browser when the release
          is built, and no coupling is assigned by Helix7. Two kinds of
          statement are kept apart. The <em>annotation</em> is the Guide to
          PHARMACOLOGY transducer assignment (primary and secondary), shown with
          the Guide target it belongs to. The <em>laboratory datasets</em> are
          the published coupling measurements GproteinDb collects (for example
          the TGF-&alpha; shedding, GEMTA and TRUPATH biosensor sets); each row
          names the laboratory, the biosensor, the ligand used, the G-protein
          families ranked by the measured parameter, and its paper. A receptor
          with neither has no coupling shown.
        </p>
      </Doc>

      <Doc id="expression" title="Expression across the body">
        <p>
          Tissue expression is the Human Protein Atlas consensus RNA dataset
          (normalized nTPM
          {stats?.tissueCount ? ` across ${stats.tissueCount} tissues` : ""}),
          joined to each receptor by the Ensembl gene identifier that UniProt
          gives for its accession, never by gene-symbol synonyms. On each
          receptor page the values drive two linked views: a stylized anatomical
          figure whose organ systems are shaded by peak expression, and a ranked
          bar chart of the top tissues. Tissues are rolled up into organ systems
          so a receptor can be browsed by the system it acts in.
        </p>
      </Doc>

      <Doc id="disease" title="Disease & genetic associations">
        <p>
          Disease links come from the Open Targets Platform, which integrates
          genetic, clinical, literature, and animal-model evidence into one
          association score per target&ndash;disease pair. Helix7 shows each
          receptor&rsquo;s top-scoring diseases, each linked by its Open Targets
          disease identifier, and the therapeutic areas they fall under. Across
          the atlas, receptors connect to{" "}
          {stats ? nf.format(stats.diseaseCount) : "—"} distinct diseases.
        </p>
        <p>
          Genetic variants are the ClinVar variation records of the receptor
          gene (GRCh38, single-gene records), shown with ClinVar&rsquo;s own
          classification, review status and conditions, and the gnomAD v4.1
          allele frequency of the same allele where gnomAD holds it. Helix7 does
          not reinterpret any classification.
        </p>
      </Doc>

      <Doc id="score" title="Development-interest score">
        <p>
          Every receptor carries a 0–100 development-interest score, designed to
          be transparent rather than a black box. It is a weighted composite of
          five signals: literature volume (30%, log-scaled so a few famous
          receptors don’t dominate), distinct ligands (20%), approved drugs
          (20%), solved structures (15%), and strength of disease evidence (15%).
          The receptor page shows the full breakdown.
        </p>
        <p>
          Each receptor is also assigned a{" "}
          <strong className="text-[var(--color-ink)]">
            Target Development Level
          </strong>
          . The four level names are those of Pharos; the rules are
          Helix7&rsquo;s own, applied in this order:{" "}
          <strong style={{ color: "var(--color-tclin)" }}>Tclin</strong> (at
          least one approved drug with a Guide-curated interaction or a ChEMBL
          drug mechanism at the receptor),{" "}
          <strong style={{ color: "var(--color-tchem)" }}>Tchem</strong> (no such
          drug, and at least one record with potency of 1 µM or better),{" "}
          <strong style={{ color: "var(--color-tbio)" }}>Tbio</strong> (neither,
          and a disease association or tissue expression is recorded), and{" "}
          <strong style={{ color: "var(--color-tdark)" }}>Tdark</strong> (none of
          these). The levels are assigned by Helix7 from its own data with these
          rules; they are not copied from Pharos and can differ from it. The
          literature count is the number of PubMed records matching the gene
          symbol or the GPCRdb receptor name in title or abstract; the exact
          query is stored with each receptor.
        </p>
      </Doc>

      <Doc id="sources" title="Data sources & licenses">
        <p>
          Helix7 aggregates public data and preserves attribution on every
          record. Each receptor page carries source links, and the underlying
          databases are listed below — see the{" "}
          <Link href="/docs/licenses">Citation &amp; licenses</Link> page for the
          full licenses and required citations.
        </p>
        <div className="mt-4 space-y-2 not-prose">
          {SOURCES.map((s) => (
            <a
              key={s.id}
              href={s.url}
              target="_blank"
              rel="noopener noreferrer"
              className="panel panel-hover block p-3.5"
            >
              <div className="flex items-center justify-between gap-3">
                <span className="font-semibold text-[var(--color-ink)]">
                  {s.name}
                </span>
                <span className="mono-label shrink-0">{s.license}</span>
              </div>
              <p className="mt-1 text-sm text-[var(--color-ink-muted)]">{s.role}</p>
              <p className="mt-0.5 text-xs text-[var(--color-ink-faint)]">
                {s.citation}
              </p>
            </a>
          ))}
        </div>
      </Doc>

      <Doc id="pipeline" title="How the data is assembled">
        <p>
          A staged Python pipeline builds each release. It takes the receptor
          list, classification and structures from GPCRdb; resolves every
          accession in UniProtKB for names and for the Ensembl, NCBI Gene and
          HGNC identifiers that join the other sources; cross-checks structures
          against RCSB PDB; reads expression from the Human Protein Atlas,
          ligand data from the Guide to Pharmacology, ChEMBL and PubChem, disease
          associations from Open Targets, and variants from ClinVar and gnomAD;
          merges the ligand sources; validates every PubMed identifier; computes
          the development-interest score; and loads MariaDB. Each stage records
          the upstream version it read and what it kept, dropped and withheld in
          a release manifest. Releases are versioned and archived; the manifest,
          bulk files and the REST API are described under{" "}
          <Link href="/download">Download</Link> and{" "}
          <Link href="/docs/api">API</Link>.
        </p>
        <p>
          A receptor is linked to ChEMBL only when its UniProt accession is a
          component of exactly one single-protein human target; a receptor whose
          accession UniProt maps to no Ensembl gene has no expression or disease
          data. These cases are counted in the manifest rather than guessed.
        </p>
      </Doc>

      <Doc id="limits" title="Scope & limitations">
        <p>
          Helix7 is a research and target-triage tool, not clinical guidance and
          not investment advice. Affinity values are aggregated across assays of
          differing design; the potency plot is best read as a distribution, not
          a single canonical number. Absence of data — no listed ligand, no
          structure — reflects the current state of the source databases, not a
          biological certainty. Always consult the primary references, which are
          linked throughout.
        </p>
      </Doc>

      <div className="mt-10 flex flex-wrap gap-3 border-t border-[var(--color-line)] pt-6 text-sm">
        <Link
          href="/browse"
          className="rounded-lg bg-[var(--color-helix)] px-4 py-2 font-semibold text-[var(--color-void)]"
        >
          Start browsing →
        </Link>
        <a
          href="https://dokhlab.org"
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-lg border border-[var(--color-line-bright)] px-4 py-2 font-semibold hover:bg-[var(--color-surface-2)]"
        >
          Dokholyan Laboratory
        </a>
      </div>
    </div>
  );
}

const TOC = [
  ["purpose", "Purpose"],
  ["scope", "Scope"],
  ["orphans", "Orphan receptors"],
  ["structure", "Structure"],
  ["ligands", "Ligands & pharmacology"],
  ["expression", "Expression"],
  ["disease", "Disease"],
  ["score", "Development score"],
  ["sources", "Sources & licenses"],
  ["pipeline", "Pipeline"],
  ["limits", "Limitations"],
];

function Toc() {
  return (
    <div className="panel mt-8 p-4">
      <div className="mono-label mb-2">On this page</div>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
        {TOC.map(([id, label]) => (
          <a
            key={id}
            href={`#${id}`}
            className="text-[var(--color-ink-muted)] hover:text-[var(--color-helix)]"
          >
            {label}
          </a>
        ))}
      </div>
    </div>
  );
}

function Doc({
  id,
  title,
  children,
}: {
  id: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className="mt-10 scroll-mt-24">
      <SectionTitle title={title} />
      <div className="space-y-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)] [&_a]:text-[var(--color-helix)] [&_strong]:font-semibold">
        {children}
      </div>
    </section>
  );
}

function ActionSwatch({
  color,
  children,
}: {
  color: string;
  children: React.ReactNode;
}) {
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      <span className="h-2 w-2 rounded-full" style={{ background: color }} />
      <span className="text-[var(--color-ink)]">{children}</span>
    </span>
  );
}
