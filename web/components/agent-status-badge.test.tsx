import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { AgentStatusBadge } from "./agent-status-badge";

const idle = { session_status: "active", heartbeat_fresh: true };

describe("AgentStatusBadge (E.20)", () => {
  it("renders Connected with the good badge style for an idle active agent", () => {
    expect(renderToStaticMarkup(<AgentStatusBadge agent={idle} />)).toBe('<span class="badge good">Connected</span>');
  });

  it("renders Busy with the working badge style while the agent holds a lease", () => {
    expect(renderToStaticMarkup(<AgentStatusBadge agent={{ ...idle, busy: true }} />)).toBe(
      '<span class="badge working">Busy</span>',
    );
  });

  it("renders Failed with the bad badge style after a failed last attempt", () => {
    expect(renderToStaticMarkup(<AgentStatusBadge agent={{ ...idle, last_attempt_failed: true }} />)).toBe(
      '<span class="badge bad">Failed</span>',
    );
  });

  it("renders Disconnected with the neutral badge style for a lost session", () => {
    expect(
      renderToStaticMarkup(<AgentStatusBadge agent={{ session_status: "lost", heartbeat_fresh: false }} />),
    ).toBe('<span class="badge neutral">Disconnected</span>');
  });
});
