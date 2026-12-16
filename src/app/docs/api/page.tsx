import Link from "next/link";
import { SectionTitle } from "@/components/ui";
import { DocsNav } from "@/components/edu/DocsNav";
import {
  API_BASE, DEFAULT_LIMIT, MAX_LIMIT, PUBLIC_URL, RATE_LIMIT_BURST, RATE_LIMIT_PER_MINUTE, TSV_MIME,
} from "@/lib/api/config";
import { exampleIds, filterVocabulary, getManifest, type Manifest } from "@/lib/api/db";
import { NOT_RECORDED, formatBuilt } from "@/lib/api/format";
import { ENDPOINTS, type Endpoint, type FieldGroup, type Param } from "@/lib/api/registry";
import { HELIX7_CITATION, HELIX7_LICENSE, LICENSES } from "@/lib/sources";

export const dynamic = "force-dynamic";
export const metadata = {
  title: "API",
  description: "The Helix7 REST API: endpoints, parameters, formats, pagination, rate limit, licensing and citation.",
};

const TOC = [
  ["overview", "Overview"],
  ["formats", "Formats"],
  ["pagination", "Pagination"],
  ["errors", "Errors"],
  ["rate-limit", "Rate limit"],
  ["endpoints", "Endpoints"],
  ["values", "Filter values"],
  ["license", "License & citation"],
] as const;

const th = "px-3 py-1.5 text-left text-[11px] font-semibold uppercase tracking-wide text-[var(--color-ink-faint)]";
const td = "px-3 py-1.5 align-top";
const code = "rounded bg-[var(--color-surface-2)] px-1 py-0.5 font-mono text-[12.5px] text-[var(--color-ink)]";

function range(p: Param): string {
  const parts: string[] = [];
  if (p.enum) parts.push(p.enum.join(" | "));
  if (p.min !== undefined && p.max !== undefined) parts.push(`${p.min} to ${p.max}`);
  else if (p.min !== undefined) parts.push(`at least ${p.min}`);
  else if (p.max !== undefined) parts.push(`at most ${p.max}`);
  if (p.default !== undefined) parts.push(`default ${p.default}`);
  return parts.join("; ");
}

export default async function ApiDocsPage() {
  let manifest: Manifest | null = null;
  let databaseDown = false;
  try { manifest = await getManifest(); } catch { databaseDown = true; }
  const ids = await exampleIds();
  const vocabulary = await filterVocabulary();
  const base = `${PUBLIC_URL}${API_BASE}`;
  const example = (e: Endpoint) =>
    `${base}${e.example}`
      .replace("{compound-id}", ids.compound ? encodeURIComponent(ids.compound) : "{compound-id}")
      .replace("{pmid}", ids.pmid ?? "{pmid}");
  const license = LICENSES[HELIX7_LICENSE];

  return (
    <div className="mx-auto max-w-4xl px-5 py-10">
      <DocsNav current="/docs/api" />
      <div className="mono-label mb-2">Programmatic access</div>
      <h1 className="text-3xl font-bold tracking-tight">REST API</h1>
      <p className="mt-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)]">
        The API gives read-only access to the data behind this website: receptors, compounds, activity records,
        structures, disease associations, expression, variants and references. It needs no key. This page is
        generated from the same endpoint registry that routes the requests, so it lists exactly the endpoints and
        parameters the server accepts. A machine-readable description is at{" "}
        <a href={`${API_BASE}/openapi.json`} className="text-[var(--color-helix)] hover:underline">{API_BASE}/openapi.json</a>;
        whole tables are on the <Link href="/download" className="text-[var(--color-helix)] hover:underline">download page</Link>.
      </p>

      <div className="panel mt-8 p-4">
        <div className="mono-label mb-2">On this page</div>
        <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
          {TOC.map(([id, label]) => (
            <a key={id} href={`#${id}`} className="text-[var(--color-ink-muted)] hover:text-[var(--color-helix)]">{label}</a>
          ))}
        </div>
      </div>

      <Doc id="overview" title="Overview">
        <p>
          Base address: <code className={code}>{base}</code>. Requests use GET (HEAD and OPTIONS are answered as
          well); any other method returns 405. Responses allow cross-origin requests
          (<code className={code}>Access-Control-Allow-Origin: *</code>).
        </p>
        <p>
          Release served now:{" "}
          <strong className="text-[var(--color-ink)]">
            {databaseDown ? "the database is not reachable" : manifest?.release?.id ?? NOT_RECORDED}
          </strong>
          {manifest?.release ? <>, built {formatBuilt(manifest.release.builtAt)}</> : null}. Every response names the
          release it was read from: successful JSON responses in the <code className={code}>release</code> field,
          and every response, errors included, in the <code className={code}>X-Helix7-Release</code> header. The
          header is absent only from 405 and 429 responses and the OPTIONS preflight, which are answered without
          reading the database, and when the database holds no manifest. <Link href="/releases">How releases are identified</Link>.
        </p>
        <p>
          A parameter that an endpoint does not declare is rejected with status 400, as is a parameter given
          twice. Text filters marked “exact match” compare the whole value and ignore letter case.
        </p>
      </Doc>

      <Doc id="formats" title="Formats">
        <p>
          JSON is the default. An endpoint that returns one object answers{" "}
          <code className={code}>{"{ release, data }"}</code>; a list answers{" "}
          <code className={code}>{"{ release, total, limit, offset, data }"}</code>, where{" "}
          <code className={code}>total</code> is the number of items that match the request before paging. For
          receptors, compounds and records the JSON keys are those of the stored documents, the same as in the
          release file helix7-&lt;release&gt;.json.gz. List items contain exactly the fields documented with the
          endpoint; a field with no stored value is <code className={code}>null</code>.
        </p>
        <p>
          List endpoints marked TSV also return tab-separated values: add{" "}
          <code className={code}>format=tsv</code> or send the header{" "}
          <code className={code}>Accept: {TSV_MIME}</code> (an explicit <code className={code}>format</code>{" "}
          parameter wins). The first line holds the column names. Booleans are 1 or 0, lists are joined with “|”,
          absent values are empty, and tabs and line breaks inside a value are replaced by a space. Fields that are
          objects or lists of objects have no TSV column. The total and the paging values travel in the headers{" "}
          <code className={code}>X-Total-Count</code>, <code className={code}>X-Limit</code> and{" "}
          <code className={code}>X-Offset</code>.
        </p>
      </Doc>

      <Doc id="pagination" title="Pagination">
        <p>
          List endpoints take <code className={code}>limit</code> (default {DEFAULT_LIMIT}, from 1 to {MAX_LIMIT}) and{" "}
          <code className={code}>offset</code> (default 0). A value outside these bounds returns status 400; it is
          not silently adjusted. Each list has a fixed order, stated with the endpoint, so consecutive pages do not
          overlap within one release. To retrieve a whole table, prefer the{" "}
          <Link href="/download">release files</Link>.
        </p>
      </Doc>

      <Doc id="errors" title="Errors">
        <p>
          An error is a JSON object <code className={code}>{'{ "error": { "code", "message" } }'}</code> with one of
          these status codes:
        </p>
        <Table head={["Status", "Code", "Meaning"]} rows={[
          ["400", "invalid_parameter", "A parameter value is malformed or out of bounds."],
          ["400", "unknown_parameter", "The endpoint does not declare the parameter."],
          ["404", "not_found", "No such endpoint, or no item with that identifier."],
          ["405", "method_not_allowed", "A method other than GET, HEAD or OPTIONS."],
          ["429", "rate_limited", "The rate limit was exceeded; see Retry-After."],
          ["500", "internal_error", "The query could not be completed."],
          ["503", "database_unavailable", "The database is not reachable."],
        ]} />
      </Doc>

      <Doc id="rate-limit" title="Rate limit">
        <p>
          Each client address may send <strong className="text-[var(--color-ink)]">{RATE_LIMIT_PER_MINUTE} requests
          per minute</strong>, with a burst of up to {RATE_LIMIT_BURST} requests at once (a token bucket of{" "}
          {RATE_LIMIT_BURST} tokens that refills at {RATE_LIMIT_PER_MINUTE} per minute). A request over the limit
          returns status 429 with a <code className={code}>Retry-After</code> header giving the wait in seconds.
          Every response carries <code className={code}>X-RateLimit-Limit</code> and{" "}
          <code className={code}>X-RateLimit-Remaining</code>. The limit applies to {API_BASE} only, not to file
          downloads.
        </p>
      </Doc>

      <Doc id="endpoints" title="Endpoints">
        <div className="panel overflow-x-auto">
          <table className="w-full text-sm">
            <tbody>
              {ENDPOINTS.map((e) => (
                <tr key={e.id} className="border-b border-[var(--color-line)] last:border-0">
                  <td className={`${td} whitespace-nowrap`}>
                    <a href={`#ep-${e.id}`} className="font-mono text-[12.5px]">{API_BASE}{e.path}</a>
                  </td>
                  <td className={td}>{e.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {ENDPOINTS.map((e) => <EndpointDoc key={e.id} endpoint={e} example={example(e)} />)}
      </Doc>

      <Doc id="values" title="Filter values in the release served">
        <p>
          The exact-match filters accept the values stored in the database. These lists are read from the release
          served now:
        </p>
        <Table head={["Parameter", "Values"]} rows={Object.entries(vocabulary).map(([name, values]) => [
          name,
          values === null ? "not available from this database" : values.length ? values.join(", ") : "none stored",
        ])} />
      </Doc>

      <Doc id="license" title="License and citation">
        <p>
          Data returned by the API are released under{" "}
          <a href={license.url} target="_blank" rel="noopener noreferrer">{HELIX7_LICENSE}</a>, like the release
          files. The integrated sources keep their own licenses and citations:{" "}
          <Link href="/docs/licenses">Citation &amp; licenses</Link>.
        </p>
        <p>
          When you use API results, cite Helix7 and state the release identifier returned with the data:
        </p>
        <div className="panel p-4 text-sm text-[var(--color-ink)]">
          {HELIX7_CITATION.text} Release {manifest?.release?.id ?? "[release identifier]"}, accessed through the REST API.
        </div>
        <p>
          <Link href="/releases">How to cite a specific release</Link> · <Link href="/download">Download the release files</Link> ·{" "}
          <a href={`${API_BASE}/openapi.json`}>OpenAPI document</a>
        </p>
      </Doc>
    </div>
  );
}

function Doc({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="mt-10 scroll-mt-24">
      <SectionTitle title={title} />
      <div className="space-y-3 text-[15px] leading-relaxed text-[var(--color-ink-muted)] [&_a]:text-[var(--color-helix)] [&_strong]:font-semibold">
        {children}
      </div>
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="panel overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead>
          <tr className="border-b border-[var(--color-line)]">
            {head.map((h) => <th key={h} className={th}>{h}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-[var(--color-line)] last:border-0">
              {row.map((cell, j) => (
                <td key={j} className={`${td} ${j === 0 ? "whitespace-nowrap font-mono text-[12.5px] text-[var(--color-ink)]" : ""}`}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function FieldsDoc({ group, tsv }: { group: FieldGroup; tsv: boolean }) {
  return (
    <div>
      <div className="mono-label mb-1.5">Response fields · {group.title}</div>
      {group.note && <p className="text-[13.5px]">{group.note}</p>}
      {group.fields.length > 0 && (
        <Table
          head={tsv ? ["Field (JSON)", "Column (TSV)", "Type", "Description"] : ["Field", "Type", "Description"]}
          rows={group.fields.map((f) =>
            tsv ? [f.name, <span key="c" className="font-mono text-[12.5px]">{f.tsv ?? "—"}</span>, f.type, f.description] : [f.name, f.type, f.description],
          )}
        />
      )}
    </div>
  );
}

function EndpointDoc({ endpoint: e, example }: { endpoint: Endpoint; example: string }) {
  return (
    <div id={`ep-${e.id}`} className="scroll-mt-24 border-t border-[var(--color-line)] pt-6">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md border border-[var(--color-line-bright)] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[var(--color-helix)]">GET</span>
        <h3 className="font-mono text-[15px] font-semibold text-[var(--color-ink)]">{API_BASE}{e.path}</h3>
        <span className="rounded-md bg-[var(--color-surface-2)] px-1.5 py-0.5 text-[11px] text-[var(--color-ink-muted)]">
          {e.kind === "list" ? (e.tsv ? "list · JSON, TSV" : "list · JSON") : "JSON"}
        </span>
      </div>
      <p className="mt-2">{e.summary}{e.description ? ` ${e.description}` : ""}</p>
      <div className="mt-3 space-y-4">
        <div>
          <div className="mono-label mb-1.5">Parameters</div>
          <Table
            head={["Name", "In", "Type", "Allowed", "Description"]}
            rows={e.params.map((p) => [p.name, p.in, p.type, range(p), p.description])}
          />
        </div>
        <div>
          <div className="mono-label mb-1.5">Example request</div>
          <pre className="panel overflow-x-auto p-3 font-mono text-[12.5px] text-[var(--color-ink)]">curl &quot;{example}&quot;</pre>
        </div>
        {e.fields.map((g) => <FieldsDoc key={g.title} group={g} tsv={e.tsv} />)}
      </div>
    </div>
  );
}
