import { describe, expect, it } from "vitest";
import { sessionBadgeClass, sessionLabel } from "../../lib/agent-sessions";
import type { AgentStatusLabel } from "../../lib/api/types";

// DEF-02 (T-C13, A9 and C9-4): the Status cell on /integrations must agree with the API's status_label. The page shows
// one status per row, so "Connected" (the green badge) must appear for an active session and for no other row.
// The simulated-agent badge needs an API source field and is not covered here (see the Tech Lead report).
const STATUS_LABELS: AgentStatusLabel[] = ["active", "disconnected", "ended"];
const SESSION_STATUSES = ["active", "lost", "closed"];

describe("Integrations status agrees with the API (DEF-02)", () => {
  for (const status_label of STATUS_LABELS) {
    for (const session_status of SESSION_STATUSES) {
      it(`status_label ${status_label} with session_status ${session_status} is shown consistently`, () => {
        const label = sessionLabel({ status_label, session_status });
        expect(label === "Connected").toBe(status_label === "active");
        expect(sessionBadgeClass(label) === "badge good").toBe(status_label === "active");
      });
    }
  }

  it("never shows a session as Connected when its status_label is disconnected or ended", () => {
    expect(sessionLabel({ status_label: "disconnected", session_status: "active" })).not.toBe("Connected");
    expect(sessionLabel({ status_label: "ended", session_status: "active" })).not.toBe("Connected");
  });
});
