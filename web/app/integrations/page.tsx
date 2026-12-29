import { Streamed } from "@/components/Streamed";
import { UnknownOrForbidden } from "@/components/ApiStates";
import { EmptyState, ErrorState, PageHeader, TableWrap } from "@/components/ui";
import { BACKGROUND_NOT_CONFIGURED, connectionBadgeClass, connectionLabel, executionLabel } from "@/lib/agent-status";
import { getConnections, listAgents } from "@/lib/api/audit-and-connections";
import { resolveProject } from "@/lib/project-session";

type SearchParams = Promise<{ project?: string }>;

// Agents and connections (C9-4). The agent list is real. GitHub and background execution are not connected yet,
// and each one says so in its own row.
export default function IntegrationsPage(props: Parameters<typeof IntegrationsContent>[0]) {
  return (
    <Streamed>
      <IntegrationsContent {...props} />
    </Streamed>
  );
}

async function IntegrationsContent({ searchParams }: { searchParams: SearchParams }) {
  const { project: raw } = await searchParams;
  const resolved = await resolveProject(raw);
  if (resolved.kind === "unavailable") return <ErrorState title="The platform API is not reachable. Try again in a moment." />;
  if (resolved.kind === "unknown") return <UnknownOrForbidden id={resolved.id} />;
  if (resolved.kind === "none") return <EmptyState title="You are not in any project yet">Ask a project admin to add you.</EmptyState>;

  const slug = resolved.project.slug;
  const [agents, connections] = await Promise.all([listAgents(slug), getConnections(slug)]);
  if (!agents.ok || !connections.ok) {
    if ((!agents.ok && agents.kind === "forbidden") || (!connections.ok && connections.kind === "forbidden")) {
      return <UnknownOrForbidden id={slug} />;
    }
    return <ErrorState title="Integrations could not be loaded. Try again in a moment." />;
  }

  return (
    <>
      <PageHeader
        title="Integrations"
        subtitle="Agents that work on requests, and the systems this project connects to. Each status is shown as it is."
      />

      <h2>Cursor agents</h2>
      {agents.data.length === 0 ? (
        <EmptyState title="No agent has registered yet">
          Manual Cursor IDE work registers an agent when it first calls the platform. Background execution is not
          configured.
        </EmptyState>
      ) : (
        <TableWrap caption="Agents in this project">
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Execution</th>
                <th>Session</th>
                <th>Last heartbeat</th>
                <th>Connection</th>
              </tr>
            </thead>
            <tbody>
              {agents.data.map((a) => {
                const connection = connectionLabel(a);
                return (
                  <tr key={a.name}>
                    <td>{a.name}</td>
                    <td>{executionLabel(a.execution_mode)}</td>
                    <td>{a.session_status}</td>
                    <td>{a.last_heartbeat_at}</td>
                    <td>
                      <span className={connectionBadgeClass(connection)}>{connection}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableWrap>
      )}
      <p className="hint">Background execution: {BACKGROUND_NOT_CONFIGURED}. Background agents are a later stage.</p>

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
