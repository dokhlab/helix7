import Link from "next/link";
import { SectionTitle } from "@/components/ui";
import { formatBuilt } from "@/lib/api/format";
import { listReleases } from "@/lib/api/releases";
import { HELIX7_CITATION } from "@/lib/sources";
import { ArchiveNotice, Deposit, LicenseLink, ReleaseLink, SourcesTable, citation } from "../_release/ReleaseViews";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "Releases",
  description: "How Helix7 releases are identified, which upstream versions each release pins, and how to cite a release.",
};

const a = "text-[var(--color-helix)] hover:underline";

export default function ReleasesPage() {
  const archive = listReleases();
  const newest = archive.releases[0];

  return (
    <div className="mx-auto max-w-4xl px-5 py-10" data-provenance>
      <div className="mono-label mb-2">Versioning</div>
      <h1 className="text-3xl font-bold tracking-tight">Releases</h1>

      <section className="mt-8">
        <SectionTitle eyebrow="Identity" title="How a release is identified" />
        <div className="space-y-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)]">
          <p>
            Every build of the Helix7 pipeline is a release. Its identifier is the UTC date of the build, written
            YYYY.MM.DD, unless the build was given an explicit identifier. The release records the time of the
            build, the version of every upstream source it read and, when the build supplied it, the commit of the
            pipeline code.
          </p>
          <p>
            A release is one directory of files, and a published release is never written again. A second build on
            the same day gets the next free identifier (YYYY.MM.DD.2, and so on), and a build told to reuse a
            published identifier stops without writing. The earlier releases are left in place: that directory is
            the archive. Each file is listed with its
            SHA-256 checksum, so a copy can be checked against the release it came from. Files:{" "}
            <Link href="/download" className={a}>Download</Link>.
          </p>
          <p>
            Every data response of the <Link href="/docs/api" className={a}>REST API</Link> carries the identifier of
            the release it was read from, in the <code>release</code> field and in the <code>X-Helix7-Release</code> header.
          </p>
        </div>
      </section>

      <section className="mt-10">
        <SectionTitle eyebrow="Reuse" title="How to cite a release" />
        <div className="space-y-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)]">
          <p>
            Cite the resource and name the release whose data you used, so that the analysis can be repeated on the
            same files:
          </p>
          <div className="panel p-5 text-sm leading-relaxed text-[var(--color-ink)]">
            {newest ? citation(newest) : `${HELIX7_CITATION.text} Release [release identifier].`}
          </div>
          <p className="text-xs text-[var(--color-ink-faint)]">
            {newest ? "Shown for the newest release; each release below gives its own text. " : ""}
            The sources integrated in Helix7 carry their own citations and licenses:{" "}
            <Link href="/docs/licenses" className={a}>Citation &amp; licenses</Link>.
          </p>
        </div>
      </section>

      <section className="mt-10">
        <SectionTitle eyebrow="Provenance" title="Upstream versions pinned by each release" />
        <ArchiveNotice archive={archive} />
        <div className="space-y-8">
          {archive.releases.map((r) => (
            <div key={r.id} id={`release-${r.id}`} className="scroll-mt-24">
              <div className="mb-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm text-[var(--color-ink-muted)]">
                <span className="text-base font-semibold"><ReleaseLink id={r.id} /></span>
                <span>built {formatBuilt(r.builtAt)}</span>
                <span>license <LicenseLink license={r.license} /></span>
              </div>
              <SourcesTable release={r} />
              <div className="mt-2"><Deposit release={r} /></div>
              <p className="mt-2 text-xs leading-relaxed text-[var(--color-ink-faint)]">Cite as: {citation(r)}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
