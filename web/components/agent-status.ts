// Execution status of a Cursor agent (E.20). Only states the API reports are shown; nothing is inferred from names.
// Pure functions, no React, so the rules are tested without a browser.

export const MANUAL_IDE = "Manual IDE";
export const BACKGROUND_NOT_CONFIGURED = "Background Not Configured";

export type ConnectionLabel = "Connected" | "Busy" | "Failed" | "Disconnected";

// The fields the status rules read. busy and last_attempt_failed come from the API change that adds them to
// GET /agents. Until that change is on main they are absent, which means false: no agent is shown as Busy or Failed.
export type AgentStatusInput = {
  session_status: string;
  heartbeat_fresh: boolean;
  busy?: boolean;
  last_attempt_failed?: boolean;
};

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
export function connectionLabel(agent: AgentStatusInput): ConnectionLabel {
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
    case "Disconnected":
      return "badge neutral";
  }
}
