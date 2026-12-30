import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AgentOut } from "../../lib/api/types";
import { SessionTable } from "./session-table";

// E.20: the Status cell of the agents table shows the execution status derived from the fields the API returns.
function session(overrides: Partial<AgentOut>): AgentOut {
  return {
    name: "agent",
    session_id: "s-1",
    execution_mode: "manual_ide",
    session_status: "active",
    status_label: "connected",
    source: "cursor_manual",
    last_heartbeat_at: "2026-12-29T10:00:00Z",
    heartbeat_fresh: true,
    ...overrides,
  };
}

function statusCell(html: string, name: string): string {
  const start = html.indexOf(`>${name}<`);
  expect(start).toBeGreaterThan(-1);
  const rowStart = html.lastIndexOf("<tr", start);
  const rowEnd = html.indexOf("</tr>", start);
  const row = html.slice(rowStart, rowEnd);
  const cells = row.split("<td>");
  return cells[3] ?? "";
}

describe("Status cell shows the execution status (E.20)", () => {
  it("shows Connected for a live manual session", () => {
    const html = renderToStaticMarkup(
      <SessionTable caption="Active agent sessions" rows={[session({ name: "live-agent" })]} />,
    );
    expect(statusCell(html, "live-agent")).toContain('<span class="badge good">Connected</span>');
  });

  it("shows Busy for a session with an active lease", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Active agent sessions"
        rows={[session({ name: "busy-agent", status_label: "busy", busy: true, active_request_code: "req-0303" })]}
      />,
    );
    expect(statusCell(html, "busy-agent")).toContain('<span class="badge working">Busy</span>');
  });

  it("shows Failed for a connected session whose last attempt failed", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Active agent sessions"
        rows={[session({ name: "failed-agent", last_attempt_failed: true })]}
      />,
    );
    expect(statusCell(html, "failed-agent")).toContain('<span class="badge bad">Failed</span>');
  });

  it("shows Disconnected for a lost session", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Agent session history"
        rows={[session({ name: "lost-agent", session_status: "lost", status_label: "disconnected", heartbeat_fresh: false })]}
      />,
    );
    expect(statusCell(html, "lost-agent")).toContain('<span class="badge attention">Disconnected</span>');
  });

  it("shows Manual IDE for an ended manual session", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Agent session history"
        rows={[session({ name: "ended-agent", session_status: "closed", status_label: "ended", heartbeat_fresh: false })]}
      />,
    );
    expect(statusCell(html, "ended-agent")).toContain('<span class="badge neutral">Manual IDE</span>');
  });

  it("shows Background Not Configured for a background session", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Agent session history"
        rows={[session({ name: "bg-agent", execution_mode: "background_agent", status_label: "background_not_configured", session_status: "lost" })]}
      />,
    );
    expect(statusCell(html, "bg-agent")).toContain('<span class="badge attention">Background Not Configured</span>');
  });

  it("shows the neutral label for a session with a field the page does not know", () => {
    const html = renderToStaticMarkup(
      <SessionTable
        caption="Active agent sessions"
        rows={[session({ name: "odd-agent", status_label: "something" as AgentOut["status_label"] })]}
      />,
    );
    expect(statusCell(html, "odd-agent")).toContain('<span class="badge neutral">Status unknown</span>');
  });
});
