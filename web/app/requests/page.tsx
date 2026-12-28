import Link from "next/link";
import { Suspense } from "react";
import { StateBadge } from "@/components/StateBadge";
import { EmptyState, LoadingState, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { REQUEST_STATES } from "@/lib/mock-data";
import { filterRequests, lookupProject, projectHref, projectRequests, targetLabel } from "@/lib/projects";

type SearchParams = Promise<{ project?: string; state?: string }>;

export default function RequestsPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading change requests" />}>
      <RequestsContent searchParams={searchParams} />
    </Suspense>
  );
}

async function RequestsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, state = "all" } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const projectId = found.project.id;

  const all = projectRequests(projectId);
  const shown = filterRequests(all, state);

  return (
    <>
      <PageHeader
        title="Change requests"
        mock
        subtitle={`Requests for ${found.project.name}. Each one moves through the same states: create, review, plan, approve, apply.`}
        actions={
          <Link className="btn primary" href={projectHref("/requests/new", projectId)}>
            New change
          </Link>
        }
      />

      <form method="get" action="/requests" aria-label="Filter requests" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={projectId} />
        <div className="field" style={{ maxWidth: 320 }}>
          <label htmlFor="f-state">State</label>
          <select id="f-state" name="state" defaultValue={state}>
            <option value="all">All states</option>
            <option value="open">Open (not finished)</option>
            {REQUEST_STATES.map((s) => (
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

      {all.length === 0 ? (
        <EmptyState title="No change requests yet" action={{ href: projectHref("/requests/new", projectId), label: "Start a change" }}>
          Requests appear here once the backend stores them (phase B). Nothing is created by this page.
        </EmptyState>
      ) : shown.length === 0 ? (
        <EmptyState title="No requests in this state">Choose another state above.</EmptyState>
      ) : (
        <TableWrap caption="Change requests">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Summary</th>
                <th>Target</th>
                <th>State</th>
                <th>Requested by</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id}>
                  <td>
                    <Link href={`/requests/${r.id}`}>{r.id}</Link>
                  </td>
                  <td>{r.summary}</td>
                  <td>{targetLabel(r.targetId)}</td>
                  <td>
                    <StateBadge state={r.state} />
                  </td>
                  <td>{r.requestedBy}</td>
                  <td>{r.createdAt}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
