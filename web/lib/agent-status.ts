import type { AgentOut } from "@/lib/api/types";

// Execution status of a Cursor agent (E.20). Only states the API reports are shown; nothing is inferred from names.

export const MANUAL_IDE = "Manual IDE";
export const BACKGROUND_NOT_CONFIGURED = "Background Not Configured";

export type ConnectionLabel = "Connected" | "Busy" | "Failed" | "Disconnected";

// Execution mode as the API stores it ("manual_ide"). The older short form "manual" is accepted too.
export function executionLabel(mode: string): string {
  if (mode === "manual_ide" || mode === "manual") return MANUAL_IDE;
  if (mode === "background" || mode === "background_not_configured") return BACKGROUND_NOT_CONFIGURED;
  return "Unknown mode";
}

// One label per agent, in this order of precedence:
// 1. Disconnected: the session is lost or closed, or the heartbeat is stale. Nothing else is shown for a dead session.
// 2. Busy: the agent holds an active lease, so it is working on a request now.
// 3. Failed: the agent is idle and its most recent attempt failed.
// 4. Connected: an active session with a fresh heartbeat and no lease.
export function connectionLabel(agent: Pick<AgentOut, "session_status" | "heartbeat_fresh" | "busy" | "last_attempt_failed">): ConnectionLabel {
  if (agent.session_status !== "active" || !agent.heartbeat_fresh) return "Disconnected";
  if (agent.busy) return "Busy";
  if (agent.last_attempt_failed) return "Failed";
  return "Connected";
}

export function connectionBadgeClass(label: ConnectionLabel): string {
  switch (label) {
    case "Connected":
      return "badge good";
    case "Busy":
      return "badge working";
    case "Failed":
      return "badge bad";
    case "Disconnected":
      return "badge neutral";
  }
}
