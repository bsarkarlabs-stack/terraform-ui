import { AgentStatusBadge } from "./agent-status-badge";
import type { AgentStatusInput } from "./agent-status";

// The agent that holds this request's lease, on the request detail (E.2, E.3). The holder is busy by definition,
// but only while its session is live: a lost or stale session shows Disconnected, never Busy.
export function AgentLeaseHolder({ name, agent }: { name: string; agent?: AgentStatusInput }) {
  const connection: AgentStatusInput = agent ?? { session_status: "active", heartbeat_fresh: true };
  return (
    <span>
      {name} <AgentStatusBadge agent={{ ...connection, busy: true }} />
    </span>
  );
}
