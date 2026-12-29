import type { AgentOut } from "@/lib/api/types";

// Agent sessions on the Integrations page (owner decision, Stage C session cap). The live sessions come from
// GET /agents and the history from GET /agents/history, both paged on the server (25 per page). Nothing is removed
// or hidden: history is kept for the record.

export const DEFAULT_PAGE_SIZE = 25;

// Execution mode as the API stores it ("manual_ide"). The older short form "manual" is accepted too.
export function executionLabel(mode: string): string {
  if (mode === "manual_ide" || mode === "manual") return "Manual IDE";
  if (mode === "background_agent" || mode === "background" || mode === "background_not_configured") {
    return "Background Not Configured";
  }
  return "Unknown mode";
}

// The label shown next to the name of a simulated agent (the test client, never a real Cursor). A9 and C9-4.
export const SIMULATED_AGENT_BADGE = "Simulated agent (test client)";

// Only a session the API registered as simulated_agent gets the badge. Any other source shows no badge.
export function isSimulatedAgent(agent: Pick<AgentOut, "source">): boolean {
  return agent.source === "simulated_agent";
}

export type SessionLabel = "Connected" | "No recent heartbeat" | "Lost" | "Ended";

// The label comes from the API's status_label, so the page and the API agree. A disconnected session is shown as
// Lost when the session itself was lost, and as No recent heartbeat when only the heartbeat is stale.
export function sessionLabel(agent: Pick<AgentOut, "status_label" | "session_status">): SessionLabel {
  if (agent.status_label === "active") return "Connected";
  if (agent.status_label === "ended") return "Ended";
  return agent.session_status === "lost" ? "Lost" : "No recent heartbeat";
}

export function sessionBadgeClass(label: SessionLabel): string {
  switch (label) {
    case "Connected":
      return "badge good";
    case "Lost":
      return "badge bad";
    case "No recent heartbeat":
    case "Ended":
      return "badge neutral";
  }
}

// The number of pages for a total. There is always at least one page, so an empty list still shows page 1 of 1.
export function pageCount(total: number, pageSize = DEFAULT_PAGE_SIZE): number {
  return Math.max(1, Math.ceil(total / pageSize));
}

// A page number from the URL. Anything that is not a positive whole number is page 1.
export function parsePage(raw: string | undefined): number {
  if (raw === undefined || !/^\d{1,6}$/.test(raw)) return 1;
  const page = Number(raw);
  return page >= 1 ? page : 1;
}
