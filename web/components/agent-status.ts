// Execution status of a Cursor agent (E.20). Only states the API reports are shown; nothing is inferred from names.
// Pure functions, no React, so the rules are tested without a browser.
import { BACKGROUND_NOT_CONFIGURED_LABEL, executionLabel } from "../lib/agent-execution-status";

export type ConnectionLabel =
  | "Connected"
  | "Busy"
  | "Failed"
  | "Disconnected"
  | typeof BACKGROUND_NOT_CONFIGURED_LABEL;

// The fields the status rules read (GET /agents). A field that is absent counts as false: no agent is shown as Busy
// or Failed without the API saying so.
export type AgentStatusInput = {
  session_status: string;
  heartbeat_fresh: boolean;
  execution_mode?: string;
  busy?: boolean;
  last_attempt_failed?: boolean;
};

// One label per agent, in the same order of precedence as status_label in the API (_status_label, platform_api.py):
// 1. Background Not Configured: a background-mode session. Nothing can run it, whatever its row says.
// 2. Disconnected: the session is lost or closed, or the heartbeat is stale. Nothing else is shown for a dead session.
// 3. Busy: the agent holds an active lease, so it is working on a request now.
// 4. Failed: the agent is idle and its most recent attempt failed. The API sends this next to the label "connected".
// 5. Connected: an active session with a fresh heartbeat and no lease.
export function connectionLabel(agent: AgentStatusInput): ConnectionLabel {
  if (agent.execution_mode !== undefined && executionLabel(agent.execution_mode) === BACKGROUND_NOT_CONFIGURED_LABEL) {
    return BACKGROUND_NOT_CONFIGURED_LABEL;
  }
  if (agent.session_status !== "active" || !agent.heartbeat_fresh) return "Disconnected";
  if (agent.busy === true) return "Busy";
  if (agent.last_attempt_failed === true) return "Failed";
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
    case BACKGROUND_NOT_CONFIGURED_LABEL:
      return "badge attention";
    case "Disconnected":
      return "badge neutral";
  }
}
