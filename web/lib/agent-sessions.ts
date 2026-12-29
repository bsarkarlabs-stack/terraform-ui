import type { AgentOut } from "@/lib/api/types";

// Agent sessions on the Integrations page (owner decision, Stage C session cap). Active sessions come first. Every
// other session (lost, closed, or with no recent heartbeat) is history: it is shown in its own paged section and is
// never deleted or hidden.

export const DEFAULT_PAGE_SIZE = 25;

// Execution mode as the API stores it ("manual_ide"). The older short form "manual" is accepted too.
export function executionLabel(mode: string): string {
  if (mode === "manual_ide" || mode === "manual") return "Manual IDE";
  if (mode === "background" || mode === "background_not_configured") return "Background Not Configured";
  return "Unknown mode";
}

export type SessionLabel = "Connected" | "No recent heartbeat" | "Lost" | "Closed";

// The session label is taken from the session and the heartbeat. Lost and closed are reported as they are, never as
// connected.
export function sessionLabel(agent: Pick<AgentOut, "session_status" | "heartbeat_fresh">): SessionLabel {
  if (agent.session_status === "closed") return "Closed";
  if (agent.session_status === "lost") return "Lost";
  return agent.heartbeat_fresh ? "Connected" : "No recent heartbeat";
}

export function sessionBadgeClass(label: SessionLabel): string {
  switch (label) {
    case "Connected":
      return "badge good";
    case "Lost":
      return "badge bad";
    case "No recent heartbeat":
    case "Closed":
      return "badge neutral";
  }
}

// Only a session that is active with a fresh heartbeat is an active session. Everything else is history.
export function isActiveSession(agent: Pick<AgentOut, "session_status" | "heartbeat_fresh">): boolean {
  return agent.session_status === "active" && agent.heartbeat_fresh;
}

// Most recent heartbeat first. An unreadable time sorts last.
function heartbeatTime(agent: Pick<AgentOut, "last_heartbeat_at">): number {
  const time = Date.parse(agent.last_heartbeat_at);
  return Number.isNaN(time) ? Number.NEGATIVE_INFINITY : time;
}

export function partitionSessions<T extends Pick<AgentOut, "session_status" | "heartbeat_fresh" | "last_heartbeat_at">>(
  agents: readonly T[],
): { active: T[]; history: T[] } {
  const active: T[] = [];
  const history: T[] = [];
  for (const agent of agents) (isActiveSession(agent) ? active : history).push(agent);
  const newestFirst = (a: T, b: T) => heartbeatTime(b) - heartbeatTime(a);
  return { active: active.sort(newestFirst), history: history.sort(newestFirst) };
}

// A page number from the URL. Anything that is not a positive whole number is page 1.
export function parsePage(raw: string | undefined): number {
  if (raw === undefined || !/^\d{1,6}$/.test(raw)) return 1;
  const page = Number(raw);
  return page >= 1 ? page : 1;
}

export function pageCount(total: number, pageSize = DEFAULT_PAGE_SIZE): number {
  return Math.max(1, Math.ceil(total / pageSize));
}

// The requested page, clamped to the last page that exists, and its items.
export function pageSlice<T>(items: readonly T[], requested: number, pageSize = DEFAULT_PAGE_SIZE) {
  const last = pageCount(items.length, pageSize);
  const page = Math.min(Math.max(1, requested), last);
  const start = (page - 1) * pageSize;
  return { page, pageCount: last, items: items.slice(start, start + pageSize) };
}
