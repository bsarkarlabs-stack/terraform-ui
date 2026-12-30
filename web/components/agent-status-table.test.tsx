import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AgentStatusTable, type AgentRow } from "./agent-status-table";

const base: AgentRow = {
  session_id: "s-1",
  name: "cursor-alpha",
  source: "cursor_manual",
  execution_mode: "manual_ide",
  session_status: "active",
  heartbeat_fresh: true,
  last_heartbeat_at: "2026-12-29T10:00:00Z",
};

describe("AgentStatusTable (E.20)", () => {
  it("shows the agent name, Manual IDE (not the raw mode), the status and the heartbeat time", () => {
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[base]} />);
    expect(html).toContain("cursor-alpha");
    expect(html).toContain("Manual IDE");
    expect(html).not.toContain("manual_ide");
    expect(html).toContain('<span class="badge good">Connected</span>');
    expect(html).toContain('<time dateTime="2026-12-29T10:00:00Z">2026-12-29T10:00:00Z</time>');
  });

  it("names the caption of the table region for assistive technology", () => {
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[base]} />);
    expect(html).toContain('aria-label="Agents"');
  });

  it("gives each row its session id, so two sessions of one agent stay apart", () => {
    const html = renderToStaticMarkup(
      <AgentStatusTable caption="Agents" projectSlug="alpha" agents={[base, { ...base, session_id: "s-2" }]} />,
    );
    expect(html.split('data-session-id="s-1"')).toHaveLength(2);
    expect(html.split('data-session-id="s-2"')).toHaveLength(2);
  });

  it("links a busy agent to the request it holds, with the project kept in the link", () => {
    const busy: AgentRow = { ...base, busy: true, active_request_code: "req-0303" };
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[busy]} />);
    expect(html).toContain('<span class="badge working">Busy</span>');
    expect(html).toContain('href="/requests/req-0303?project=alpha"');
  });

  it("does not link a busy agent when the API sends no request code", () => {
    const busy: AgentRow = { ...base, busy: true, active_request_code: null };
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[busy]} />);
    expect(html).toContain("Busy");
    expect(html).not.toContain("/requests/");
  });

  it("shows a background session as Background Not Configured with no request link, even with a lease", () => {
    const background: AgentRow = { ...base, execution_mode: "background_agent", busy: true, active_request_code: "req-0303" };
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[background]} />);
    expect(html).toContain('<span class="badge attention">Background Not Configured</span>');
    expect(html).not.toContain("Busy");
    expect(html).not.toContain("/requests/");
  });

  it("shows a lost session as Disconnected with no request link, even when it still reports a lease", () => {
    const lost: AgentRow = { ...base, session_status: "lost", heartbeat_fresh: false, busy: true, active_request_code: "req-0303" };
    const html = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[lost]} />);
    expect(html).toContain('<span class="badge neutral">Disconnected</span>');
    expect(html).not.toContain("Busy");
    expect(html).not.toContain("/requests/");
  });

  it("shows the simulated-agent badge for a simulated session, and none for a real Cursor session (A9)", () => {
    const simulated = renderToStaticMarkup(
      <AgentStatusTable caption="Agents" projectSlug="alpha" agents={[{ ...base, source: "simulated_agent" }]} />,
    );
    expect(simulated).toContain("Simulated agent (test client)");
    const real = renderToStaticMarkup(<AgentStatusTable caption="Agents" projectSlug="alpha" agents={[base]} />);
    expect(real).not.toContain("Simulated agent");
  });

  it("escapes the agent name", () => {
    const html = renderToStaticMarkup(
      <AgentStatusTable caption="Agents" projectSlug="alpha" agents={[{ ...base, name: "<img src=x>" }]} />,
    );
    expect(html).toContain("&lt;img src=x&gt;");
    expect(html).not.toContain("<img");
  });
});
