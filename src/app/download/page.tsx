import Link from "next/link";
import { SectionTitle } from "@/components/ui";
import { formatBuilt } from "@/lib/api/format";
import { listReleases } from "@/lib/api/releases";
import { releaseId } from "@/lib/api/db";
import { ArchiveNotice, Deposit, FilesTable, ReleaseFacts, ReleaseLink, SourcesTable } from "../_release/ReleaseViews";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "Download",
  description: "Bulk download of every Helix7 release: data files with row counts, sizes and SHA-256 checksums.",
};

export default async function DownloadPage() {
  const archive = listReleases();
  const [current, ...earlier] = archive.releases;
  const served = await releaseId();

  return (
    <div className="mx-auto max-w-4xl px-5 py-10" data-provenance>
      <div className="mono-label mb-2">Bulk data</div>
      <h1 className="text-3xl font-bold tracking-tight">Download</h1>
      <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-[var(--color-ink-muted)]">
        Every build of Helix7 is a release with its own identifier and its own set of files. The files of the
        current release are listed below with the row count, size and SHA-256 checksum recorded when the release
        was built. Earlier releases stay available in the archive. The same data are served record by record
        through the{" "}
        <Link href="/docs/api" className="text-[var(--color-helix)] hover:underline">REST API</Link>.
      </p>

      <ArchiveNotice archive={archive} />

      {current && (
        <>
          <section className="mt-8">
            <SectionTitle eyebrow="Current release" title={`Release ${current.id}`} />
            <div className="panel p-5">
              <ReleaseFacts release={current} />
              <div className="mt-3"><Deposit release={current} /></div>
              {served && served !== current.id && (
                <p className="mt-3 text-sm text-[var(--color-ink-muted)]">
                  The website and the API currently serve release <span className="font-mono">{served}</span>, not
                  this one.
                </p>
              )}
            </div>
          </section>

          <section className="mt-10">
            <SectionTitle eyebrow="Files" title="Files of this release" />
            <FilesTable release={current} />
            <p className="mt-3 text-xs leading-relaxed text-[var(--color-ink-faint)]">
              Files ending in .gz are gzip-compressed. To check a download, compute its SHA-256 (for example{" "}
              <code>sha256sum {current.files[0]?.file ?? "FILE"}</code>) and compare it with the value in the table.
            </p>
          </section>

          <section className="mt-10">
            <SectionTitle eyebrow="Provenance" title="Upstream versions in this release" />
            <SourcesTable release={current} />
          </section>
        </>
      )}

      {archive.state === "ok" && (
        <section className="mt-10">
          <SectionTitle eyebrow="Archive" title="Earlier releases" />
          {earlier.length === 0 ? (
            <p className="text-sm text-[var(--color-ink-muted)]">
              The archive holds no earlier release.
            </p>
          ) : (
            <div className="panel overflow-x-auto">
              <table className="w-full text-sm">
                <tbody>
                  {earlier.map((r) => (
                    <tr key={r.id} className="border-b border-[var(--color-line)] last:border-0">
                      <td className="px-3 py-2"><ReleaseLink id={r.id} /></td>
                      <td className="px-3 py-2 text-[var(--color-ink-muted)]">built {formatBuilt(r.builtAt)}</td>
                      <td className="px-3 py-2 text-right text-[var(--color-ink-muted)]">
                        {r.files.length} {r.files.length === 1 ? "file" : "files"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-sm text-[var(--color-ink-muted)]">
            How releases are identified and how to cite one:{" "}
            <Link href="/releases" className="text-[var(--color-helix)] hover:underline">Releases</Link>.
          </p>
        </section>
      )}
    </div>
  );
}
