import Link from "next/link";
import type { AgentSource } from "../lib/api/types";
import { AgentName } from "../app/integrations/agent-name";
import { TableWrap } from "./ui";
import { AgentStatusBadge } from "./agent-status-badge";
import { executionLabel } from "../lib/agent-execution-status";
import { connectionLabel, type AgentStatusInput } from "./agent-status";

// One agent session as the agent views show it (GET /agents). active_request_code is set only with an active lease on
// a request the caller may see. Otherwise it is null and no request link is shown.
// source comes from the agent list; AgentName uses it for the simulated-agent badge (A9).
export type AgentRow = AgentStatusInput & {
  session_id: string;
  name: string;
  source: AgentSource;
  execution_mode: string;
  last_heartbeat_at: string;
  active_request_code?: string | null;
};

// The agents of one project with their E.20 status. The same labels are used on every agent view.
export function AgentStatusTable({
  caption,
  projectSlug,
  agents,
}: {
  caption: string;
  projectSlug: string;
  agents: AgentRow[];
}) {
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
          {agents.map((agent) => {
            // A lost or closed session is never shown as working on a request, even if it still has a lease.
            const showsRequest = connectionLabel(agent) === "Busy" && Boolean(agent.active_request_code);
            return (
              // One name can have several sessions, so the row carries the session id (not a credential).
              <tr key={agent.session_id} data-session-id={agent.session_id}>
                <td>
                  <AgentName agent={agent} />
                </td>
                <td>{executionLabel(agent.execution_mode)}</td>
                <td>
                  <AgentStatusBadge agent={agent} />
                  {showsRequest && agent.active_request_code && (
                    <>
                      {" "}
                      <Link href={`/requests/${encodeURIComponent(agent.active_request_code)}?project=${encodeURIComponent(projectSlug)}`}>
                        {agent.active_request_code}
                      </Link>
                    </>
                  )}
                </td>
                <td>
                  <time dateTime={agent.last_heartbeat_at}>{agent.last_heartbeat_at}</time>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </TableWrap>
  );
}
