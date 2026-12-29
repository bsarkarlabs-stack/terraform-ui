import Link from "next/link";
import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { AgentStatusTable } from "@/components/agent-status-table";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { getConnections, listAgentHistory, listAgents } from "@/lib/api/audit-and-connections";
import type { AgentOut } from "@/lib/api/types";
import {
  DEFAULT_PAGE_SIZE,
  executionLabel,
  pageCount,
  parsePage,
  sessionBadgeClass,
  sessionLabel,
} from "@/lib/agent-sessions";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string; active_page?: string; history_page?: string }>;

// Agents and connections (C9-4). The live sessions are listed first (GET /agents). Disconnected and ended sessions are
// the history (GET /agents/history), paged in their own section. Both are paged on the server, 25 per page. Nothing is
// removed or hidden. GitHub and background execution are not connected yet, and each one says so in its own row.
export default function IntegrationsPage(props: Parameters<typeof IntegrationsContent>[0]) {
  return (
    <Streamed>
      <IntegrationsContent {...props} />
    </Streamed>
  );
}

// Previous and next links for one section. The other section's page and the project are kept in the link.
function Pager({
  label,
  page,
  pages,
  href,
}: {
  label: string;
  page: number;
  pages: number;
  href: (page: number) => string;
}) {
  if (pages <= 1) return null;
  return (
    <nav aria-label={`${label} pages`} className="hint">
      {page > 1 && <Link href={href(page - 1)}>Previous page</Link>} Page {page} of {pages}.{" "}
      {page < pages && <Link href={href(page + 1)}>Next page</Link>}
    </nav>
  );
}

function SessionTable({ caption, rows }: { caption: string; rows: AgentOut[] }) {
  return (
    <TableWrap caption={caption}>
      <table>
        <thead>
          <tr>
            <th>Agent</th>
            <th>Execution</th>
            <th>Status</th>
            <th>Last heartbeat</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((a) => {
            const label = sessionLabel(a);
            return (
              <tr key={a.session_id}>
                <td>{a.name}</td>
                <td>{executionLabel(a.execution_mode)}</td>
                <td>
                  <span className={sessionBadgeClass(label)}>{label}</span>
                </td>
                <td>
                  <time dateTime={a.last_heartbeat_at}>{a.last_heartbeat_at}</time>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </TableWrap>
  );
}

async function IntegrationsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw, active_page, history_page } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const activeRequested = parsePage(active_page);
  const historyRequested = parsePage(history_page);
  const [live, history, connections] = await Promise.all([
    listAgents(slug, { page: activeRequested, pageSize: DEFAULT_PAGE_SIZE }),
    listAgentHistory(slug, { page: historyRequested, pageSize: DEFAULT_PAGE_SIZE }),
    getConnections(slug),
  ]);
  if (!live.ok || !history.ok || !connections.ok) {
    const forbidden = [live, history, connections].some((r) => !r.ok && r.kind === "forbidden");
    if (forbidden) return <UnknownOrForbidden id={slug} />;
    return <ErrorState title="Integrations could not be loaded. Try again in a moment." />;
  }

  const activeTotal = live.data.total;
  const historyTotal = history.data.total;
  const activePages = pageCount(activeTotal);
  const historyPages = pageCount(historyTotal);
  // Each section's link keeps the other section on the page it is on.
  const pageHref = (section: "active_page" | "history_page", value: number) => {
    const params = new URLSearchParams({
      project: slug,
      active_page: String(activeRequested),
      history_page: String(historyRequested),
    });
    params.set(section, String(value));
    return `/integrations?${params.toString()}`;
  };

  return (
    <>
      <PageHeader
        title="Integrations"
        subtitle="Agents that work on requests, and the systems this project connects to. Each status is shown as it is."
      />

      <h2>Cursor agents</h2>
      {activeTotal === 0 && historyTotal === 0 ? (
        <EmptyState title="No agent has registered yet">
          Manual Cursor IDE work registers an agent when it first calls the platform. Background execution is not
          configured.
        </EmptyState>
      ) : (
        <>
          <h3>Active sessions</h3>
          {activeTotal === 0 ? (
            <p className="hint">No agent is connected right now.</p>
          ) : activeRequested > activePages ? (
            <p className="hint">
              This page is past the last one. <Link href={pageHref("active_page", activePages)}>Go to page {activePages}</Link>.
            </p>
          ) : (
            <>
              <AgentStatusTable caption="Active agent sessions" projectSlug={slug} agents={live.data.items} />
              <Pager
                label="Active sessions"
                page={activeRequested}
                pages={activePages}
                href={(p) => pageHref("active_page", p)}
              />
            </>
          )}

          <h3>Session history</h3>
          {historyTotal === 0 ? (
            <p className="hint">No earlier sessions.</p>
          ) : historyRequested > historyPages ? (
            <p className="hint">
              This page is past the last one. <Link href={pageHref("history_page", historyPages)}>Go to page {historyPages}</Link>.
            </p>
          ) : (
            <>
              <SessionTable caption="Agent session history" rows={history.data.items} />
              <Pager
                label="Session history"
                page={historyRequested}
                pages={historyPages}
                href={(p) => pageHref("history_page", p)}
              />
            </>
          )}
        </>
      )}
      <p className="hint">Background execution: not configured. Background agents are a later stage.</p>

      <h2>Systems</h2>
      <TableWrap caption="Connection status">
        <table>
          <thead>
            <tr>
              <th>System</th>
              <th>Status</th>
              <th>Note</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>AWS accounts</td>
              <td>{connections.data.aws_accounts.length} reference(s)</td>
              <td>References only. Read access is checked in a later stage.</td>
            </tr>
            <tr>
              <td>Source repositories</td>
              <td>{connections.data.repositories.length} reference(s)</td>
              <td>Stored by name. GitHub push and Actions are not connected yet.</td>
            </tr>
            <tr>
              <td>GitHub Actions</td>
              <td>Not connected</td>
              <td>Plan and apply workflows arrive in Stage G.</td>
            </tr>
            <tr>
              <td>HashiCorp Terraform MCP</td>
              <td>Not connected</td>
              <td>Set up in Stage E, with the registry toolset only.</td>
            </tr>
          </tbody>
        </table>
      </TableWrap>
    </>
  );
}
