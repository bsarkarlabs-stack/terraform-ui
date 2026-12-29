import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AgentLeaseHolder } from "./agent-lease-holder";

const live = { session_status: "active", heartbeat_fresh: true };

describe("AgentLeaseHolder (E.2, E.3)", () => {
  it("names the agent that holds this request's lease with a Busy badge", () => {
    const html = renderToStaticMarkup(<AgentLeaseHolder name="cursor-alpha" agent={live} />);
    expect(html).toContain("cursor-alpha");
    expect(html).toContain('<span class="badge working">Busy</span>');
  });

  it("shows Busy when the holder's connection is not known yet, because it holds the lease", () => {
    const html = renderToStaticMarkup(<AgentLeaseHolder name="cursor-alpha" />);
    expect(html).toContain('<span class="badge working">Busy</span>');
  });

  it("shows Disconnected, not Busy, when the holder's session was lost", () => {
    const html = renderToStaticMarkup(
      <AgentLeaseHolder name="cursor-alpha" agent={{ session_status: "lost", heartbeat_fresh: false }} />,
    );
    expect(html).toContain('<span class="badge neutral">Disconnected</span>');
    expect(html).not.toContain("Busy");
  });

  it("shows Disconnected when the heartbeat is stale even if the session is still active", () => {
    const html = renderToStaticMarkup(
      <AgentLeaseHolder name="cursor-alpha" agent={{ session_status: "active", heartbeat_fresh: false }} />,
    );
    expect(html).toContain("Disconnected");
    expect(html).not.toContain("Busy");
  });
});
