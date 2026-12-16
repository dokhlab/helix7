import { getStats, getTreeSearchIndex, getTree } from "@/lib/data";
import { PhyloTree } from "@/components/PhyloTree";
import { ClassificationGuide } from "@/components/edu/ClassificationGuide";
import { SourceNote, SRC } from "@/components/SourceNote";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "Classification tree",
  description:
    "A radial tree of the entire human GPCRome, laid out by the GPCRdb classification hierarchy (class, ligand type, family, receptor) and colored by receptor class. It is not a sequence phylogeny.",
};

export default async function TreePage() {
  const [tree, stats, searchIndex] = await Promise.all([
    getTree(),
    getStats(),
    getTreeSearchIndex(),
  ]);

  return (
    <div className="mx-auto max-w-[1100px] px-5 py-8" data-block>
      <div className="mono-label mb-1">Classification tree</div>
      <h1 className="text-2xl font-semibold tracking-tight">Classification tree of the human GPCRome</h1>
      <p className="mt-1 max-w-2xl text-sm text-[var(--color-ink-muted)]" data-testid="tree-basis">
        The layout follows the GPCRdb classification hierarchy (class → ligand type → family → receptor) and
        is not a sequence phylogeny.
      </p>
      <p className="mt-2 max-w-2xl text-sm text-[var(--color-ink-muted)]">
        Leaf size scales with development interest, color marks the class. Search by gene symbol or
        receptor name (e.g. ADRB2, dopamine receptor, mu opioid) to highlight one or more receptors and trace
        their path through the hierarchy; hover to inspect, click a leaf to open it. Click a class, ligand-type
        or family node to collapse or expand its branch; zoom with the mouse wheel, a pinch or the buttons, and
        drag to pan.
      </p>

      <div className="mt-6">
        {tree ? (
          <PhyloTree tree={tree} searchIndex={searchIndex} />
        ) : (
          <div className="panel px-5 py-16 text-center text-[var(--color-ink-muted)]">
            The classification tree has not been built. Run the ETL pipeline.
          </div>
        )}
      </div>

      <ClassificationGuide stats={stats} />
      <SourceNote
        items={[
          { what: "Hierarchy and receptor counts", ...SRC.gpcrdb },
          { what: "Leaf size (development-interest score)", ...SRC.helix7, href: "/docs#score" },
        ]}
      />
    </div>
  );
}
