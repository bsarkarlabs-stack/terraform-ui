import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AgentListView } from "./agent-list-view";
import type { AgentRow } from "./agent-status-table";

const agent = (n: number): AgentRow => ({
  session_id: `s-${n}`,
  name: `cursor-${n}`,
  source: "cursor_manual",
  execution_mode: "manual_ide",
  session_status: "active",
  heartbeat_fresh: true,
  last_heartbeat_at: "2026-12-29T10:00:00Z",
});

describe("AgentListView (E.20)", () => {
  it("says no agent is connected when the project has no live session, and keeps the background note", () => {
    const html = renderToStaticMarkup(<AgentListView projectSlug="alpha" agents={[]} total={0} page={1} />);
    expect(html).toContain("No agent is connected right now");
    expect(html).not.toContain("<table");
    expect(html).toContain("Background Not Configured");
  });

  it("lists the agents of the current page with their status", () => {
    const html = renderToStaticMarkup(
      <AgentListView projectSlug="alpha" agents={[agent(1), agent(2)]} total={2} page={1} />,
    );
    expect(html).toContain('aria-label="Active agent sessions"');
    expect(html).toContain("cursor-1");
    expect(html).toContain("cursor-2");
    expect(html).toContain("Manual IDE");
    expect(html).not.toContain("Next page");
  });

  it("links to the next page with the project kept in the link", () => {
    const rows = [agent(1)];
    const html = renderToStaticMarkup(<AgentListView projectSlug="alpha" agents={rows} total={30} page={1} />);
    expect(html).toContain("Page 1 of 2.");
    expect(html).toContain('href="/agents?project=alpha&amp;page=2"');
    expect(html).not.toContain("Previous page");
  });

  it("links back to the previous page from the second page", () => {
    const html = renderToStaticMarkup(<AgentListView projectSlug="alpha" agents={[agent(26)]} total={30} page={2} />);
    expect(html).toContain('href="/agents?project=alpha&amp;page=1"');
    expect(html).toContain("Page 2 of 2.");
  });

  it("says the page is past the last one and links to the last page", () => {
    const html = renderToStaticMarkup(<AgentListView projectSlug="alpha" agents={[]} total={30} page={5} />);
    expect(html).toContain("This page is past the last one");
    expect(html).toContain('href="/agents?project=alpha&amp;page=2"');
    expect(html).not.toContain("<table");
  });

  it("points to the session history on Integrations for ended and disconnected sessions", () => {
    const html = renderToStaticMarkup(<AgentListView projectSlug="alpha" agents={[agent(1)]} total={1} page={1} />);
    expect(html).toContain('href="/integrations?project=alpha"');
  });
});
