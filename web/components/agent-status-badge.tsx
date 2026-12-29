import { connectionBadgeClass, connectionLabel, type AgentStatusInput } from "./agent-status";

// One agent's connection state as a badge (E.20). The label and the style come from the same rules as the tests.
export function AgentStatusBadge({ agent }: { agent: AgentStatusInput }) {
  const label = connectionLabel(agent);
  return <span className={connectionBadgeClass(label)}>{label}</span>;
}
