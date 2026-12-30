import type { ReactElement, ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AgentOut } from "../../lib/api/types";

const api = vi.hoisted(() => ({ listAgents: vi.fn() }));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
}));
vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: () => null }));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/components/agent-list-view", async () => await import("../../components/agent-list-view"));
vi.mock("@/lib/agent-sessions", async () => await import("../../lib/agent-sessions"));
vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({ kind: "ok", project: { slug: "alpha" } }),
}));
vi.mock("@/lib/api/audit-and-connections", () => api);

import AgentsPage from "./page";

function agent(overrides: Partial<AgentOut>): AgentOut {
  return {
    name: "cursor-alpha",
    session_id: "s-1",
    execution_mode: "manual_ide",
    session_status: "active",
    status_label: "connected",
    source: "cursor_manual",
    last_heartbeat_at: "2026-12-29T10:00:00Z",
    heartbeat_fresh: true,
    busy: false,
    active_request_code: null,
    last_attempt_failed: false,
    ...overrides,
  };
}

// The page wraps its async content in Streamed. The test renders that content directly, so no Suspense is needed.
async function render(items: AgentOut[]): Promise<string> {
  api.listAgents.mockResolvedValue({ ok: true, data: { items, total: items.length } });
  const outer = AgentsPage({ searchParams: Promise.resolve({ project: "alpha" }) }) as ReactElement<{
    children: ReactElement<Record<string, unknown>>;
  }>;
  const inner = outer.props.children;
  return renderToStaticMarkup((await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props)) as ReactElement);
}

describe("Agents page shows each status_label of GET /agents (E.20-1)", () => {
  beforeEach(() => api.listAgents.mockReset());

  it.each<[string, Partial<AgentOut>, string]>([
    ["connected", {}, '<span class="badge good">Connected</span>'],
    ["busy", { busy: true, active_request_code: "req-0303" }, '<span class="badge working">Busy</span>'],
    [
      "background_not_configured",
      { execution_mode: "background_agent" },
      '<span class="badge attention">Background Not Configured</span>',
    ],
  ])("%s", async (status_label, fields, badge) => {
    const html = await render([agent({ status_label: status_label as AgentOut["status_label"], ...fields })]);
    expect(html).toContain(badge);
    expect(html.includes('href="/requests/req-0303?project=alpha"')).toBe(status_label === "busy");
  });
});
