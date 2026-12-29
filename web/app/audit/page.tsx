import Link from "next/link";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { Streamed } from "@/components/Streamed";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listAudit } from "@/lib/api/audit-and-connections";
import { auditFilterParams, parseAuditFilters } from "@/lib/audit-filters";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{
  project?: string;
  outcome?: string;
  action?: string;
  request?: string;
  from?: string;
  to?: string;
  page?: string;
}>;

const PAGE_SIZE = 50;

// Who did what in the project. Refused actions are kept too (B.8). Admins and auditors read it (C7-3).
export default function AuditPage(props: Parameters<typeof AuditContent>[0]) {
  return (
    <Streamed>
      <AuditContent {...props} />
    </Streamed>
  );
}

async function AuditContent({ searchParams }: { searchParams: SearchParams }) {
  const query = await searchParams;
  const resolved = await resolveProject(query.project);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  // Invalid filter values are dropped here (see parseAuditFilters), so the form shows what is really applied.
  const filters = parseAuditFilters({
    outcome: query.outcome,
    action: query.action,
    request: query.request,
    from: query.from,
    to: query.to,
  });
  const page = Math.max(1, Number.parseInt(query.page ?? "1", 10) || 1);
  // One extra row tells us whether a next page exists.
  const listed = await listAudit(slug, {
    ...filters,
    offset: (page - 1) * PAGE_SIZE,
    limit: PAGE_SIZE + 1,
  });
  if (!listed.ok) {
    if (listed.kind === "forbidden") return <ForbiddenState what="read the audit log" />;
    if (listed.kind === "not_found") return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="The audit log could not be loaded. Try again in a moment." />;
  }
  const hasNext = listed.data.length > PAGE_SIZE;
  const rows = listed.data.slice(0, PAGE_SIZE);
  // Paging keeps every filter, so Next and Previous show the same filtered list.
  const pageHref = (target: number) => {
    const params = auditFilterParams(filters);
    params.set("project", slug);
    params.set("page", String(target));
    return `/audit?${params.toString()}`;
  };

  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle={`Who did what in ${resolved.project.name}. Refused actions are kept too.`}
      />

      <form method="get" action="/audit" aria-label="Filter audit events" className="panel" style={{ marginBottom: 16 }}>
        <input type="hidden" name="project" value={slug} />
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-outcome">Outcome</label>
          <select id="f-outcome" name="outcome" defaultValue={filters.outcome ?? "all"}>
            <option value="all">All</option>
            <option value="allowed">Allowed</option>
            <option value="denied">Denied</option>
            <option value="error">Error</option>
          </select>
        </div>
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-action">Action</label>
          <input id="f-action" name="action" type="text" maxLength={64} defaultValue={filters.action ?? ""} placeholder="for example access.denied" />
        </div>
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-request">Request code</label>
          <input id="f-request" name="request" type="text" maxLength={32} defaultValue={filters.requestCode ?? ""} placeholder="for example req-0101" />
        </div>
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-from">From date</label>
          <input id="f-from" name="from" type="date" defaultValue={filters.since?.slice(0, 10) ?? ""} />
        </div>
        <div className="field" style={{ maxWidth: 260 }}>
          <label htmlFor="f-to">To date</label>
          <input id="f-to" name="to" type="date" defaultValue={filters.until?.slice(0, 10) ?? ""} />
        </div>
        <p>
          <button className="btn secondary" type="submit">
            Apply
          </button>
        </p>
      </form>

      {rows.length === 0 ? (
        <EmptyState title="No events">No event matches this filter.</EmptyState>
      ) : (
        <>
          <TableWrap caption="Audit events">
            <table>
              <thead>
                <tr>
                  <th>When</th>
                  <th>Who</th>
                  <th>Action</th>
                  <th>Item</th>
                  <th>Outcome</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((e, i) => (
                  <tr key={`${e.created_at}-${e.action}-${i}`}>
                    <td>{e.created_at}</td>
                    <td>{e.actor_id}</td>
                    <td>
                      <code>{e.action}</code>
                    </td>
                    <td>
                      {e.target_type === "request" && e.target_id ? (
                        <Link href={`/requests/${encodeURIComponent(e.target_id)}?project=${encodeURIComponent(slug)}`}>
                          {e.target_id}
                        </Link>
                      ) : (
                        (e.target_id ?? "-")
                      )}
                    </td>
                    <td>
                      <span className={`badge ${e.outcome === "allowed" ? "good" : "bad"}`}>{e.outcome}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
          <nav aria-label="Pages" style={{ display: "flex", gap: 12, marginTop: 12 }}>
            {page > 1 && <Link href={pageHref(page - 1)}>Previous page</Link>}
            <span className="hint">Page {page}</span>
            {hasNext && <Link href={pageHref(page + 1)}>Next page</Link>}
          </nav>
        </>
      )}
    </>
  );
}
