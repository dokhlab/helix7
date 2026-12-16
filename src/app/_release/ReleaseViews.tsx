import Link from "next/link";
import { PUBLIC_URL } from "@/lib/api/config";
import { NOT_RECORDED, formatBuilt, formatBytes, formatCount, formatDay, text } from "@/lib/api/format";
import { downloadPath, type Archive, type ReleaseInfo } from "@/lib/api/releases";
import { HELIX7_CITATION, LICENSES } from "@/lib/sources";

const th = "px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]";
const td = "px-3 py-2 align-top";
const link = "text-[var(--color-helix)] hover:underline";

export function LicenseLink({ license }: { license: string | null }) {
  if (!license) return <span>{NOT_RECORDED}</span>;
  const known = (LICENSES as Record<string, { url: string } | undefined>)[license];
  return known ? (
    <a href={known.url} target="_blank" rel="noopener noreferrer" className={link}>{license}</a>
  ) : (
    <span>{license}</span>
  );
}

/** Identifier, build time, license and pipeline commit of one release, as recorded in its index.json. */
export function ReleaseFacts({ release }: { release: ReleaseInfo }) {
  const rows: [string, React.ReactNode][] = [
    ["Release", <span key="id" className="font-mono text-[var(--color-ink)]">{release.id}</span>],
    ["Built", formatBuilt(release.builtAt)],
    ["License", <LicenseLink key="lic" license={release.license} />],
    ["Pipeline commit", release.gitCommit ? <span key="c" className="font-mono">{release.gitCommit}</span> : NOT_RECORDED],
  ];
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1.5 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-[var(--color-ink-faint)]">{label}</dt>
          <dd className="text-[var(--color-ink-muted)]">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Upstream versions pinned by a release: one row per source in its index.json. */
export function SourcesTable({ release }: { release: ReleaseInfo }) {
  const names = Object.keys(release.sources).sort((a, b) => a.localeCompare(b));
  if (!names.length) {
    return <p className="text-sm text-[var(--color-ink-muted)]">Upstream versions: {NOT_RECORDED} for this release.</p>;
  }
  return (
    <div className="panel overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-[var(--color-line)]">
            <th className={th}>Source</th>
            <th className={th}>Version</th>
            <th className={th}>Retrieved</th>
            <th className={th}>How it was read</th>
          </tr>
        </thead>
        <tbody>
          {names.map((name) => {
            const s = release.sources[name] ?? {};
            return (
              <tr key={name} className="border-b border-[var(--color-line)] last:border-0">
                <td className={`${td} font-medium text-[var(--color-ink)]`}>{name}</td>
                <td className={`${td} text-[var(--color-ink-muted)]`}>{text(s.version)}</td>
                <td className={`${td} whitespace-nowrap text-[var(--color-ink-muted)]`}>
                  {typeof s.retrievedAt === "string" ? formatDay(s.retrievedAt) : text(s.retrievedAt)}
                </td>
                <td className={`${td} break-all text-xs text-[var(--color-ink-muted)]`}>
                  {[s.mode, s.file ?? s.url ?? s.endpoint].filter((x) => typeof x === "string" && x).join(": ") || "live service"}
                  {typeof s.liveDownloadError === "string" && (
                    <span className="block">live download on the build day failed: {s.liveDownloadError}</span>
                  )}
                  {typeof s.sha256Of === "string" && (
                    <span className="block">the sha256 is of {s.sha256Of}</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Files of a release with row count, size and SHA-256, as recorded in its index.json. */
export function FilesTable({ release }: { release: ReleaseInfo }) {
  if (!release.files.length) {
    return <p className="text-sm text-[var(--color-ink-muted)]">The index of release {release.id} lists no files.</p>;
  }
  return (
    <div className="panel overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-[var(--color-line)]">
            <th className={th}>File</th>
            <th className={`${th} text-right`}>Rows</th>
            <th className={`${th} text-right`}>Size</th>
            <th className={th}>SHA-256</th>
          </tr>
        </thead>
        <tbody>
          {release.files.map((f) => (
            <tr key={f.file} className="border-b border-[var(--color-line)] last:border-0">
              <td className={`${td} whitespace-nowrap`}>
                <a href={downloadPath(release.id, f.file)} className={`${link} font-medium`} download>
                  {f.file}
                </a>
              </td>
              <td className={`${td} text-right tabular-nums text-[var(--color-ink-muted)]`}>{formatCount(f.rows)}</td>
              <td
                className={`${td} whitespace-nowrap text-right tabular-nums text-[var(--color-ink-muted)]`}
                title={f.bytes === null ? undefined : `${formatCount(f.bytes)} bytes`}
              >
                {formatBytes(f.bytes)}
              </td>
              <td className={`${td} break-all font-mono text-[11px] text-[var(--color-ink-faint)]`}>{f.sha256 ?? NOT_RECORDED}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Plain statement when there is nothing to list. */
export function ArchiveNotice({ archive }: { archive: Archive }) {
  if (archive.state === "ok") return null;
  return (
    <div className="panel mt-8 p-5 text-sm leading-relaxed text-[var(--color-ink-muted)]">
      {archive.state === "absent"
        ? "The release directory does not exist on this server, so no release files are available here."
        : "The release directory holds no release, so no release files are available here."}
    </div>
  );
}

/** Citation text of one release; the address is the page that lists its files. */
export function citation(release: ReleaseInfo): string {
  const built = release.builtAt ? `, built ${formatDay(release.builtAt)}` : "";
  const doi = release.doi ? ` https://doi.org/${release.doi}` : "";
  return `${HELIX7_CITATION.text} Release ${release.id}${built}. ${PUBLIC_URL}/download/${encodeURIComponent(release.id)}${doi}`;
}

/** Rendered only for a release whose index.json records a DOI. */
export function Deposit({ release }: { release: ReleaseInfo }) {
  if (!release.doi) return null;
  return (
    <p className="text-sm text-[var(--color-ink-muted)]">
      {/^10\.5281\/zenodo\./i.test(release.doi)
        ? "This release is also deposited at Zenodo: "
        : "This release is also archived under the DOI "}
      <a href={`https://doi.org/${release.doi}`} target="_blank" rel="noopener noreferrer" className={link}>
        https://doi.org/{release.doi}
      </a>
    </p>
  );
}

export function ReleaseLink({ id }: { id: string }) {
  return (
    <Link href={`/download/${encodeURIComponent(id)}`} className={`${link} font-mono`}>
      {id}
    </Link>
  );
}
