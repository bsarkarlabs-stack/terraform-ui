import { Suspense } from "react";
import { EmptyState, LoadingState, MockNotice, PageHeader, TableWrap, UnknownProject } from "@/components/ui";
import { lookupProject, projectAudit } from "@/lib/projects";

type SearchParams = Promise<{ project?: string; outcome?: string }>;

export default function AuditPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <Suspense fallback={<LoadingState label="Loading audit events" />}>
      <AuditContent searchParams={searchParams} />
    </Suspense>
  );
}

async function AuditContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, outcome = "all" } = await searchParams;
  const found = lookupProject(raw);
  if (!("project" in found)) return <UnknownProject id={found.unknownId} />;
  const projectId = found.project.id;

  const events = projectAudit(projectId)
    .filter((e) => outcome === "all" || e.outcome === outcome)
    .sort((a, b) => b.at.localeCompare(a.at));

  return (
    <>
      <PageHeader
        title="Audit log"
        mock
        subtitle={`Who did what in ${found.project.name}. Refused actions are kept too.`}
      />
      <MockNotice>Events are examples. The real log is written by the backend (phase B) and the MCP activity file.</MockNotice>

      <form method="get" action="/audit" aria-label="Filter audit events" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={projectId} />
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-outcome">Outcome</label>
          <select id="f-outcome" name="outcome" defaultValue={outcome}>
            <option value="all">All</option>
            <option value="ok">OK</option>
            <option value="refused">Refused</option>
          </select>
        </div>
        <p>
          <button className="btn secondary" type="submit">
            Apply
          </button>
        </p>
      </form>

      {events.length === 0 ? (
        <EmptyState title="No events">No event matches this filter.</EmptyState>
      ) : (
        <TableWrap caption="Audit events">
          <table>
            <thead>
              <tr>
                <th>When</th>
                <th>Who</th>
                <th>Action</th>
                <th>Request</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {events.map((e) => (
                <tr key={`${e.at}-${e.action}-${e.subject}`}>
                  <td>{e.at}</td>
                  <td>{e.actor}</td>
                  <td>
                    <code>{e.action}</code>
                  </td>
                  <td>{e.subject}</td>
                  <td>
                    <span className={`badge ${e.outcome === "ok" ? "good" : "bad"}`}>{e.outcome}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      )}
    </>
  );
}
