import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AgentSource } from "../../lib/api/types";
import { AgentName } from "./agent-name";

// A9 and C9-4: the simulated-agent badge is shown next to the agent name only for source simulated_agent. The
// Integrations table is one layout for every width (it scrolls sideways on small screens), so this checks the markup
// that both layouts render.
const BADGE = "Simulated agent (test client)";

function render(name: string, source: AgentSource) {
  return renderToStaticMarkup(<AgentName agent={{ name, source }} />);
}

describe("simulated-agent badge on the Integrations page (A9, C9-4)", () => {
  it("shows the badge text next to the name for a simulated agent", () => {
    const html = render("e2e-sim-agent", "simulated_agent");
    expect(html).toContain("e2e-sim-agent");
    expect(html).toContain(`<span class="badge neutral">${BADGE}</span>`);
    expect(html.indexOf("e2e-sim-agent")).toBeLessThan(html.indexOf(BADGE));
  });

  it("never shows the badge for a real Cursor IDE session", () => {
    const html = render("cursor-owner", "cursor_manual");
    expect(html).toBe("cursor-owner");
    expect(html).not.toContain("Simulated");
    expect(html).not.toContain("test client");
  });

  it("never shows the badge for a dashboard source", () => {
    const html = render("dashboard-agent", "dashboard");
    expect(html).toBe("dashboard-agent");
    expect(html).not.toContain("Simulated");
  });

  it("does not take the badge from the name: a real Cursor agent named like the test client gets no badge", () => {
    const html = render("e2e-sim-agent", "cursor_manual");
    expect(html).not.toContain(BADGE);
  });
});
