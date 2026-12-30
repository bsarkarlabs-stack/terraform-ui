import { describe, expect, it, vi, beforeEach } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { ReactElement, ReactNode } from "react";

const api = vi.hoisted(() => ({
  listAgents: vi.fn(),
  listAgentHistory: vi.fn(),
  getConnections: vi.fn(),
}));

vi.mock("next/link", () => ({
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

vi.mock("@/components/Streamed", () => ({ Streamed: ({ children }: { children: ReactNode }) => children }));
vi.mock("@/components/ApiStates", () => ({ UnknownOrForbidden: () => null }));
vi.mock("@/components/ui", async () => await import("../../components/ui"));
vi.mock("@/components/agent-status-table", async () => await import("../../components/agent-status-table"));
vi.mock("@/components/agent-status", async () => await import("../../components/agent-status"));
vi.mock("@/lib/agent-sessions", async () => await import("../../lib/agent-sessions"));
vi.mock("@/lib/project-session", () => ({
  resolveProject: async () => ({ kind: "ok", project: { slug: "alpha" } }),
}));
vi.mock("@/lib/api/audit-and-connections", () => api);

import IntegrationsPage from "./page";

const agent = (overrides: Record<string, unknown>) => ({
  name: "cursor-alpha",
  session_id: "s-1",
  execution_mode: "manual_ide",
  session_status: "active",
  status_label: "connected",
  last_heartbeat_at: "2026-12-29T10:00:00Z",
  heartbeat_fresh: true,
  ...overrides,
});

// The page wraps its async content in Streamed. The test renders that content directly, so no Suspense is needed.
async function renderIntegrations(): Promise<string> {
  const outer = IntegrationsPage({ searchParams: Promise.resolve({ project: "alpha" }) }) as ReactElement<{
    children: ReactElement<{ searchParams: Promise<{ project: string }> }>;
  }>;
  const inner = outer.props.children;
  const content = await (inner.type as (props: unknown) => Promise<ReactNode>)(inner.props);
  return renderToStaticMarkup(content as ReactElement);
}

describe("Integrations agent status (E.20)", () => {
  beforeEach(() => {
    api.listAgents.mockReset();
    api.listAgentHistory.mockReset();
    api.getConnections.mockReset();
    api.listAgentHistory.mockResolvedValue({ ok: true, data: { items: [], total: 0 } });
    api.getConnections.mockResolvedValue({ ok: true, data: { aws_accounts: [], repositories: [] } });
  });

  it("shows the active sessions with the shared status table and its labels", async () => {
    api.listAgents.mockResolvedValue({ ok: true, data: { items: [agent({})], total: 1 } });
    const html = await renderIntegrations();
    expect(html).toContain('aria-label="Active agent sessions"');
    expect(html).toContain("cursor-alpha");
    expect(html).toContain("Manual IDE");
    expect(html).toContain('<span class="badge good">Connected</span>');
  });

  it("shows a busy session as Busy with a link to its request, and a background session as not configured", async () => {
    api.listAgents.mockResolvedValue({
      ok: true,
      data: {
        items: [
          agent({ status_label: "busy", busy: true, active_request_code: "req-0303" }),
          agent({ session_id: "s-2", status_label: "background_not_configured", execution_mode: "background_agent" }),
        ],
        total: 2,
      },
    });
    const html = await renderIntegrations();
    expect(html).toContain('<span class="badge working">Busy</span>');
    expect(html).toContain('href="/requests/req-0303?project=alpha"');
    expect(html).toContain('<span class="badge attention">Background Not Configured</span>');
    expect(html).not.toContain(">Connected<");
  });

  it("shows a lost active session as Disconnected, not Connected", async () => {
    api.listAgents.mockResolvedValue({
      ok: true,
      data: {
        items: [agent({ session_status: "lost", status_label: "disconnected", heartbeat_fresh: false })],
        total: 1,
      },
    });
    const html = await renderIntegrations();
    expect(html).toContain('<span class="badge neutral">Disconnected</span>');
    expect(html).not.toContain("Connected");
  });

  it("makes no API call beyond the three the page already loads", async () => {
    api.listAgents.mockResolvedValue({ ok: true, data: { items: [agent({})], total: 1 } });
    await renderIntegrations();
    expect(api.listAgents).toHaveBeenCalledTimes(1);
    expect(api.listAgentHistory).toHaveBeenCalledTimes(1);
    expect(api.getConnections).toHaveBeenCalledTimes(1);
  });
});
