// Execution status of one agent session, shown in the Status column of the Integrations agents table (Stage E, E.20).
// This is a pure mapping from fields the agents API already returns (AgentOut): execution_mode, session_status,
// status_label, heartbeat_fresh and last_attempt_failed. It adds no field to the API. A value that is missing or not recognised gets the
// neutral label, never a guess.

export const EXECUTION_STATUS_LABELS = [
  "Manual IDE",
  "Background Not Configured",
  "Connected",
  "Busy",
  "Disconnected",
  "Failed",
] as const;

export type ExecutionStatusLabel = (typeof EXECUTION_STATUS_LABELS)[number];

export const UNKNOWN_EXECUTION_STATUS = "Status unknown";

export type ExecutionStatusView = ExecutionStatusLabel | typeof UNKNOWN_EXECUTION_STATUS;

// The fields the mapping reads. Optional and nullable on purpose: a field the API did not send must come out as the
// neutral label, not as a default.
export type AgentStatusFields = {
  execution_mode?: string | null;
  session_status?: string | null;
  status_label?: string | null;
  heartbeat_fresh?: boolean | null;
  last_attempt_failed?: boolean | null;
};

// Stored modes. "manual_ide" is the value the API writes; "manual" is the older short form the label code accepts.
// "background_agent" is the reserved value in the schema; the background executor is NotConfigured, so it never runs.
const MANUAL_MODES: readonly string[] = ["manual_ide", "manual"];
const BACKGROUND_MODES: readonly string[] = ["background_agent", "background", "background_not_configured"];

export const MANUAL_IDE_LABEL = "Manual IDE";
export const BACKGROUND_NOT_CONFIGURED_LABEL = "Background Not Configured";
export const UNKNOWN_MODE_LABEL = "Unknown mode";

// The one execution-mode label for the stored mode (review item 10). Used by the Integrations table and the agent
// status components, so every page names a mode the same way. A value that is not a known mode gets "Unknown mode".
export function executionLabel(mode: string): string {
  if (MANUAL_MODES.includes(mode)) return MANUAL_IDE_LABEL;
  if (BACKGROUND_MODES.includes(mode)) return BACKGROUND_NOT_CONFIGURED_LABEL;
  return UNKNOWN_MODE_LABEL;
}

// Rules, in order:
// - A background mode is "Background Not Configured" whatever the session says: nothing can run it.
// - A session the API marks disconnected (lost, or no heartbeat within the timeout) is "Disconnected".
// - An ended manual session has no live connection, so it shows the mode: "Manual IDE".
// - A live session ("connected" or "busy") needs an active stored status and a fresh heartbeat. A stale heartbeat is
//   "Disconnected", also with a lease.
// - "busy" (an active lease) is "Busy". "connected" is "Failed" when the last attempt failed, otherwise "Connected".
// - Anything else (unknown mode, unknown status, a missing field, or fields that contradict each other) is neutral.
export function agentExecutionStatus(agent: AgentStatusFields | null | undefined): ExecutionStatusView {
  if (!agent) return UNKNOWN_EXECUTION_STATUS;
  const mode = agent.execution_mode;
  if (typeof mode !== "string") return UNKNOWN_EXECUTION_STATUS;
  if (BACKGROUND_MODES.includes(mode)) return "Background Not Configured";
  if (!MANUAL_MODES.includes(mode)) return UNKNOWN_EXECUTION_STATUS;

  switch (agent.status_label) {
    case "connected":
    case "busy":
      if (agent.session_status !== "active") return UNKNOWN_EXECUTION_STATUS;
      if (agent.heartbeat_fresh === false) return "Disconnected";
      if (agent.heartbeat_fresh !== true) return UNKNOWN_EXECUTION_STATUS;
      if (agent.status_label === "busy") return "Busy";
      return agent.last_attempt_failed === true ? "Failed" : "Connected";
    case "disconnected":
      return "Disconnected";
    case "ended":
      return "Manual IDE";
    default:
      return UNKNOWN_EXECUTION_STATUS;
  }
}

// Each label maps to an existing badge style (components and app/globals.css). Nothing new is styled.
export function executionStatusBadgeClass(view: ExecutionStatusView): string {
  switch (view) {
    case "Connected":
      return "badge good";
    case "Busy":
      return "badge working";
    case "Failed":
      return "badge bad";
    case "Background Not Configured":
    case "Disconnected":
      return "badge attention";
    case "Manual IDE":
    case UNKNOWN_EXECUTION_STATUS:
      return "badge neutral";
  }
}
