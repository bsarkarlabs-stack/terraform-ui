import Link from "next/link";
import { ForbiddenState, UnknownOrForbidden } from "@/components/ApiStates";
import { Streamed } from "@/components/Streamed";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { listAudit } from "@/lib/api/audit-and-connections";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string; outcome?: string; page?: string }>;

const PAGE_SIZE = 50;
const OUTCOMES = ["all", "ok", "refused"] as const;

// Who did what in the project. Refused actions are kept too (B.8). Admins and auditors read it (C7-3).
export default function AuditPage(props: Parameters<typeof AuditContent>[0]) {
  return (
    <Streamed>
      <AuditContent {...props} />
    </Streamed>
  );
}

async function AuditContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, outcome: rawOutcome, page: rawPage } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const outcome = (OUTCOMES as readonly string[]).includes(rawOutcome ?? "") ? (rawOutcome as string) : "all";
  const page = Math.max(1, Number.parseInt(rawPage ?? "1", 10) || 1);
  // One extra row tells us whether a next page exists.
  const listed = await listAudit(slug, {
    outcome: outcome === "all" ? undefined : outcome,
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
  const base = `/audit?project=${encodeURIComponent(slug)}&outcome=${outcome}`;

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
                      <span className={`badge ${e.outcome === "ok" ? "good" : "bad"}`}>{e.outcome}</span>
                    </td>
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
