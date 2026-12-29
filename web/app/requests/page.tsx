import Link from "next/link";
import { Suspense } from "react";
import { StateBadge } from "@/components/StateBadge";
import { EmptyState, ErrorState, LoadingState, PageHeader, TableWrap } from "@/components/ui";
import { listRequests } from "@/lib/api/requests";
import type { RequestOut } from "@/lib/api/types";
import { resolveProject } from "@/lib/project-session";
import { UnknownOrForbidden } from "@/components/ApiStates";

type SearchParams = Promise<{ project?: string; state?: string; page?: string }>;

export const PAGE_SIZE = 25;
export const REQUEST_STATE_OPTIONS = [
  "Pending",
  "Claimed",
  "CodeReady",
  "NeedsCorrection",
  "Validated",
  "Completed",
  "Failed",
  "Rejected",
] as const;

export default function RequestsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading change requests" />}>
      <RequestsContent searchParams={searchParams} />
    </Suspense>
  );
}

export function pageNumber(raw: string | undefined): number {
  const n = Number(raw);
  return Number.isInteger(n) && n >= 1 && n <= 10000 ? n : 1;
}

export function stateFilter(raw: string | undefined): string | undefined {
  return raw && (REQUEST_STATE_OPTIONS as readonly string[]).includes(raw) ? raw : undefined;
}

async function RequestsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, state: rawState, page: rawPage } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const state = stateFilter(rawState);
  const page = pageNumber(rawPage);
  // One extra row tells us whether a next page exists.
  const listed = await listRequests(slug, { state, offset: (page - 1) * PAGE_SIZE, limit: PAGE_SIZE + 1 });
  if (!listed.ok) {
    if (listed.kind === "not_found" || listed.kind === "forbidden") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Change requests could not be loaded. Try again in a moment." />;
  }
  const hasNext = listed.data.length > PAGE_SIZE;
  const rows: RequestOut[] = listed.data.slice(0, PAGE_SIZE);
  const base = `/requests?project=${encodeURIComponent(slug)}${state ? `&state=${encodeURIComponent(state)}` : ""}`;

  return (
    <>
      <PageHeader
        title="Change requests"
        subtitle={`Requests for ${resolved.project.name}. Each one moves through the same states, from Pending to Completed.`}
        actions={
          <Link className="btn primary" href={`/requests/new?project=${encodeURIComponent(slug)}`}>
            New change
          </Link>
        }
      />

      <form method="get" action="/requests" aria-label="Filter requests" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={slug} />
        <div className="field" style={{ maxWidth: 320 }}>
          <label htmlFor="f-state">State</label>
          <select id="f-state" name="state" defaultValue={state ?? "all"}>
            <option value="all">All states</option>
            {REQUEST_STATE_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
        <p>
          <button className="btn secondary" type="submit">
            Apply
          </button>
        </p>
      </form>

      {rows.length === 0 ? (
        page === 1 ? (
          <EmptyState title="No change requests yet" action={{ href: `/requests/new?project=${encodeURIComponent(slug)}`, label: "Start a change" }}>
            Requests you submit appear here. Cursor requests appear here too, with origin Cursor.
          </EmptyState>
        ) : (
          <EmptyState title="No more requests">
            <Link href={`${base}&page=1`}>Back to the first page</Link>
          </EmptyState>
        )
      ) : (
        <>
          <TableWrap caption="Change requests">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Summary</th>
                  <th>Target</th>
                  <th>Operation</th>
                  <th>Origin</th>
                  <th>State</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.code}>
                    <td className="nowrap">
                      <Link href={`/requests/${encodeURIComponent(r.code)}?project=${encodeURIComponent(slug)}`}>{r.code}</Link>
                    </td>
                    <td>{r.summary}</td>
                    <td>{r.target_key}</td>
                    <td>{r.operation}</td>
                    <td>{r.origin === "cursor" ? "Cursor" : "Dashboard"}</td>
                    <td>
                      <StateBadge state={r.state} />
                    </td>
                    <td>{r.created_at}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          <nav aria-label="Pages" style={{ display: "flex", gap: 12, marginTop: 12 }}>
            {page > 1 && <Link href={`${base}&page=${page - 1}`}>Previous page</Link>}
            <span className="hint">Page {page}</span>
            {hasNext && <Link href={`${base}&page=${page + 1}`}>Next page</Link>}
          </nav>
        </>
      )}
    </>
  );
}
