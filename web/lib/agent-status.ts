import type { AgentOut } from "@/lib/api/types";

// Execution status of a Cursor agent (E.20). Only states the API actually reports are shown. "Failed" needs the last
// attempt's outcome, which the agents list does not carry yet, so it is not shown until the API adds it.

export const MANUAL_IDE = "Manual IDE";
export const BACKGROUND_NOT_CONFIGURED = "Background Not Configured";

export type ConnectionLabel = "Connected" | "Busy" | "Disconnected";

// Execution mode as the API stores it ("manual_ide"). The older short form "manual" is accepted too.
export function executionLabel(mode: string): string {
  if (mode === "manual_ide" || mode === "manual") return MANUAL_IDE;
  if (mode === "background" || mode === "background_not_configured") return BACKGROUND_NOT_CONFIGURED;
  return "Unknown mode";
}

// Connection state from the session and the heartbeat. Busy means the agent holds an active lease; the caller passes
// that in because the agents list does not carry it yet.
export function connectionLabel(agent: Pick<AgentOut, "session_status" | "heartbeat_fresh">, busy = false): ConnectionLabel {
  if (agent.session_status !== "active" || !agent.heartbeat_fresh) return "Disconnected";
  return busy ? "Busy" : "Connected";
}

export function connectionBadgeClass(label: ConnectionLabel): string {
  return label === "Connected" ? "badge good" : label === "Busy" ? "badge working" : "badge neutral";
}
