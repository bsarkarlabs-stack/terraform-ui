import { describe, expect, it } from "vitest";
import {
  DEFAULT_PAGE_SIZE,
  executionLabel,
  isSimulatedAgent,
  pageCount,
  parsePage,
  SIMULATED_AGENT_BADGE,
  sessionBadgeClass,
  sessionLabel,
} from "./agent-sessions";

describe("session labels follow the API's status_label", () => {
  it("shows Connected for a live session", () => {
    expect(sessionLabel({ status_label: "connected", session_status: "active" })).toBe("Connected");
  });

  it("shows Busy for a session with an active lease", () => {
    expect(sessionLabel({ status_label: "busy", session_status: "active" })).toBe("Busy");
  });

  it("shows Background Not Configured for a background session, whatever its stored status", () => {
    expect(sessionLabel({ status_label: "background_not_configured", session_status: "active" })).toBe(
      "Background Not Configured",
    );
    expect(sessionLabel({ status_label: "background_not_configured", session_status: "lost" })).toBe(
      "Background Not Configured",
    );
  });

  it("shows Ended for an ended session, never as connected", () => {
    expect(sessionLabel({ status_label: "ended", session_status: "closed" })).toBe("Ended");
  });

  it("shows Lost for a disconnected session whose stored status is lost", () => {
    expect(sessionLabel({ status_label: "disconnected", session_status: "lost" })).toBe("Lost");
  });

  it("shows No recent heartbeat for a disconnected session that is still stored as active", () => {
    expect(sessionLabel({ status_label: "disconnected", session_status: "active" })).toBe("No recent heartbeat");
  });

  it("maps each label to an existing badge style", () => {
    expect(sessionBadgeClass("Connected")).toBe("badge good");
    expect(sessionBadgeClass("Busy")).toBe("badge working");
    expect(sessionBadgeClass("Background Not Configured")).toBe("badge attention");
    expect(sessionBadgeClass("Lost")).toBe("badge bad");
    expect(sessionBadgeClass("No recent heartbeat")).toBe("badge neutral");
    expect(sessionBadgeClass("Ended")).toBe("badge neutral");
  });
});

describe("execution label", () => {
  it("shows the stored manual_ide mode as Manual IDE, not the raw value", () => {
    expect(executionLabel("manual_ide")).toBe("Manual IDE");
    expect(executionLabel("manual")).toBe("Manual IDE");
  });

  it("shows background modes as Background Not Configured", () => {
    expect(executionLabel("background")).toBe("Background Not Configured");
    expect(executionLabel("background_not_configured")).toBe("Background Not Configured");
    expect(executionLabel("background_agent")).toBe("Background Not Configured");
  });

  it("does not invent a label for an unknown mode", () => {
    expect(executionLabel("something_else")).toBe("Unknown mode");
  });
});

describe("paging (default 25 per page)", () => {
  it("uses 25 as the default page size", () => {
    expect(DEFAULT_PAGE_SIZE).toBe(25);
  });

  it("counts pages from the total, with at least one page when empty", () => {
    expect(pageCount(0)).toBe(1);
    expect(pageCount(25)).toBe(1);
    expect(pageCount(26)).toBe(2);
    expect(pageCount(51)).toBe(3);
    expect(pageCount(7, 5)).toBe(2);
  });

  it("reads the page from the URL, and anything that is not a positive whole number is page 1", () => {
    expect(parsePage("3")).toBe(3);
    expect(parsePage(undefined)).toBe(1);
    expect(parsePage("")).toBe(1);
    expect(parsePage("0")).toBe(1);
    expect(parsePage("-2")).toBe(1);
    expect(parsePage("2.5")).toBe(1);
    expect(parsePage("abc")).toBe(1);
  });
});

describe("simulated-agent badge (A9, C9-4)", () => {
  it("uses the exact badge text", () => {
    expect(SIMULATED_AGENT_BADGE).toBe("Simulated agent (test client)");
  });

  it("is shown only for the simulated_agent source", () => {
    expect(isSimulatedAgent({ source: "simulated_agent" })).toBe(true);
    expect(isSimulatedAgent({ source: "cursor_manual" })).toBe(false);
    expect(isSimulatedAgent({ source: "dashboard" })).toBe(false);
  });
});
