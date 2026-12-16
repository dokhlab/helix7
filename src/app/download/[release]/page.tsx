import Link from "next/link";
import { notFound } from "next/navigation";
import { SectionTitle } from "@/components/ui";
import { getRelease, listReleases, validReleaseId } from "@/lib/api/releases";
import { Deposit, FilesTable, ReleaseFacts, SourcesTable, citation } from "../../_release/ReleaseViews";

export const dynamic = "force-dynamic";

export async function generateMetadata({ params }: { params: Promise<{ release: string }> }) {
  const { release } = await params;
  return { title: validReleaseId(release) ? `Release ${release}` : "Release" };
}

export default async function ReleasePage({ params }: { params: Promise<{ release: string }> }) {
  const { release: id } = await params;
  const release = validReleaseId(id) ? getRelease(id) : null;
  if (!release) notFound();
  const newest = listReleases().releases[0]?.id;

  return (
    <div className="mx-auto max-w-4xl px-5 py-10" data-provenance>
      <div className="mono-label mb-2">
        <Link href="/download" className="hover:text-[var(--color-helix)]">Download</Link> / release
      </div>
      <h1 className="text-3xl font-bold tracking-tight">Release {release.id}</h1>
      <p className="mt-3 text-[15px] text-[var(--color-ink-muted)]">
        {newest === release.id
          ? "This is the newest release in the archive."
          : newest
            ? <>An earlier release. The newest is <Link href={`/download/${encodeURIComponent(newest)}`} className="font-mono text-[var(--color-helix)] hover:underline">{newest}</Link>.</>
            : null}
      </p>

      <section className="mt-8">
        <div className="panel p-5">
          <ReleaseFacts release={release} />
          <div className="mt-3"><Deposit release={release} /></div>
        </div>
      </section>

      <section className="mt-10">
        <SectionTitle eyebrow="Files" title="Files of this release" />
        <FilesTable release={release} />
      </section>

      <section className="mt-10">
        <SectionTitle eyebrow="Provenance" title="Upstream versions in this release" />
        <SourcesTable release={release} />
      </section>

      <section className="mt-10">
        <SectionTitle eyebrow="Reuse" title="How to cite this release" />
        <div className="panel p-5 text-sm leading-relaxed text-[var(--color-ink)]">{citation(release)}</div>
      </section>
    </div>
  );
}
