import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AgentOut } from "../../lib/api/types";
import { SessionTable } from "./session-table";

// DEF-02b: every agent name on the Integrations page uses AgentName, so the simulated-agent badge shows in the active
// sessions table and in the session history table alike. These render the same SessionTable that page.tsx uses for
// both sections, with the same captions.
const BADGE = "Simulated agent (test client)";
const BADGE_MARKUP = `<span class="badge neutral">${BADGE}</span>`;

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

const simulated = session({ name: "e2e-sim-agent", session_id: "sim-1", source: "simulated_agent" });
const cursor = session({ name: "cursor-owner", session_id: "cur-1", source: "cursor_manual" });
const dashboard = session({ name: "dashboard-agent", session_id: "dash-1", source: "dashboard" });

function countBadges(html: string): number {
  return html.split(BADGE_MARKUP).length - 1;
}

describe("simulated-agent badge in every agent-name cell of the Integrations tables (DEF-02b)", () => {
  it("shows the badge beside a simulated agent in the active sessions table", () => {
    const html = renderToStaticMarkup(
      <SessionTable caption="Active agent sessions" rows={[simulated, cursor]} />,
    );
    expect(html).toContain("e2e-sim-agent");
    expect(html).toContain(BADGE_MARKUP);
    expect(countBadges(html)).toBe(1);
  });

  it("shows the badge beside a simulated agent in the session history table", () => {
    const html = renderToStaticMarkup(
      <SessionTable caption="Agent session history" rows={[simulated, cursor]} />,
    );
    expect(html).toContain("e2e-sim-agent");
    expect(html).toContain(BADGE_MARKUP);
    expect(countBadges(html)).toBe(1);
  });

  it("shows the badge once per simulated row and never on a cursor_manual or dashboard row", () => {
    const rows = [simulated, cursor, dashboard];
    for (const caption of ["Active agent sessions", "Agent session history"]) {
      const html = renderToStaticMarkup(<SessionTable caption={caption} rows={rows} />);
      expect(countBadges(html)).toBe(1);
      const cursorCell = html.slice(html.indexOf("cursor-owner"), html.indexOf("</td>", html.indexOf("cursor-owner")));
      expect(cursorCell).not.toContain("Simulated");
      expect(cursorCell).not.toContain("test client");
    }
  });

  it("shows no badge for a cursor_manual row in either table", () => {
    for (const caption of ["Active agent sessions", "Agent session history"]) {
      const html = renderToStaticMarkup(<SessionTable caption={caption} rows={[cursor]} />);
      expect(html).toContain("cursor-owner");
      expect(html).not.toContain("Simulated");
      expect(html).not.toContain("test client");
      expect(countBadges(html)).toBe(0);
    }
  });

  it("shows the badge once beside a simulated agent, whatever its status label is", () => {
    const rows: [Partial<AgentOut>, string][] = [
      [{ status_label: "connected" }, "Connected"],
      [{ status_label: "busy", busy: true }, "Busy"],
      [{ status_label: "background_not_configured", execution_mode: "background_agent" }, "Background Not Configured"],
    ];
    for (const [fields, shown] of rows) {
      const html = renderToStaticMarkup(
        <SessionTable caption="Active agent sessions" rows={[{ ...simulated, ...fields }]} />,
      );
      expect(countBadges(html)).toBe(1);
      expect(html).toContain(`">${shown}</span>`);
    }
  });

  it("does not show the badge for a real Cursor agent that is named like the test client", () => {
    const impostor = session({ name: "e2e-sim-agent", session_id: "imp-1", source: "cursor_manual" });
    const html = renderToStaticMarkup(<SessionTable caption="Active agent sessions" rows={[impostor]} />);
    expect(html).toContain("e2e-sim-agent");
    expect(html).not.toContain(BADGE);
  });
});
