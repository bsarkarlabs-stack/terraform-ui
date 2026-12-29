import { TableWrap } from "../../components/ui";
import type { AgentOut } from "../../lib/api/types";
import { agentExecutionStatus, executionStatusBadgeClass } from "../../lib/agent-execution-status";
import { executionLabel } from "../../lib/agent-sessions";
import { AgentName } from "./agent-name";

// One agent session table. The active sessions and the session history both use this table, so every agent name on
// the Integrations page goes through AgentName (the simulated-agent badge, A9, C9-4). Do not render a name here any
// other way. The Status cell is the execution status (E.20), derived from the fields the API returns.
export function SessionTable({ caption, rows }: { caption: string; rows: AgentOut[] }) {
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
            const status = agentExecutionStatus(a);
            return (
              <tr key={a.session_id}>
                <td>
                  <AgentName agent={a} />
                </td>
                <td>{executionLabel(a.execution_mode)}</td>
                <td>
                  <span className={executionStatusBadgeClass(status)}>{status}</span>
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
