import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RecoveryTimelineView, eventLabel, type RecoveryTimeline } from "./recovery-timeline-panel";

const SESSION = "22222222-2222-4222-8222-222222222222";
const ATTEMPT = "44444444-4444-4444-8444-444444444444";

const timeline: RecoveryTimeline = {
  request_code: "REQ-1",
  events: [
    { id: 12, type: "agent.lost", agent_session_id: SESSION, job_attempt_id: null, created_at: "2026-12-31T12:00:00Z" },
    { id: 13, type: "lease.expired", agent_session_id: null, job_attempt_id: ATTEMPT, created_at: "2026-12-31T12:02:00Z" },
  ],
  counts_by_type: { "agent.lost": 1, "lease.expired": 1 },
  rows: { leases: { expired: 1 }, job_attempts: { expired: 1 }, code_revisions: 0 },
  rule_violations: [],
};

describe("RecoveryTimelineView (E04)", () => {
  it("shows the platform event IDs, readable labels and a short session and attempt id", () => {
    const html = renderToStaticMarkup(<RecoveryTimelineView data={timeline} />);
    expect(html).toContain("<td>12</td>");
    expect(html).toContain("<td>13</td>");
    expect(html).toContain("Agent lost (heartbeat silent)");
    expect(html).toContain("Lease expired");
    expect(html).toContain("22222222");
    expect(html).toContain("44444444");
    expect(html).not.toContain("agent.lost");
  });

  it("states the row counts and that the rules hold when there are no violations", () => {
    const html = renderToStaticMarkup(<RecoveryTimelineView data={timeline} />);
    expect(html).toContain("Leases: expired: 1. Attempts: expired: 1. Code revisions: 0.");
    expect(html).toContain("The timeline follows the recovery rules.");
  });

  it("lists rule violations as they are found, never hides them", () => {
    const html = renderToStaticMarkup(
      <RecoveryTimelineView data={{ ...timeline, rule_violations: ["event 13: request.retry_queued without a lease.expired before it"] }} />,
    );
    expect(html).toContain("request.retry_queued without a lease.expired before it");
    expect(html).not.toContain("The timeline follows the recovery rules.");
  });

  it("says so when the request has no recovery events", () => {
    const html = renderToStaticMarkup(<RecoveryTimelineView data={{ ...timeline, events: [] }} />);
    expect(html).toContain("No recovery events for this request yet.");
  });

  it("gives an unknown event type a neutral label, not the raw stored value", () => {
    expect(eventLabel("job.created")).toBe("Other recovery event");
  });
});
