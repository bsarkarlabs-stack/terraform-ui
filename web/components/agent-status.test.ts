import { describe, expect, it } from "vitest";
import {
  BACKGROUND_NOT_CONFIGURED_LABEL,
  MANUAL_IDE_LABEL,
  executionLabel,
} from "../lib/agent-execution-status";
import { connectionBadgeClass, connectionLabel, type AgentStatusInput } from "./agent-status";

// A fresh, active, idle agent whose last attempt did not fail. Each test changes only the field it is about.
const idle: AgentStatusInput = {
  session_status: "active",
  heartbeat_fresh: true,
  busy: false,
  last_attempt_failed: false,
};

describe("executionLabel (E.20)", () => {
  it("shows the stored manual_ide mode as Manual IDE, not the raw value", () => {
    expect(executionLabel("manual_ide")).toBe(MANUAL_IDE_LABEL);
    expect(executionLabel("manual")).toBe(MANUAL_IDE_LABEL);
  });

  it("shows background modes as Background Not Configured", () => {
    expect(executionLabel("background")).toBe(BACKGROUND_NOT_CONFIGURED_LABEL);
    expect(executionLabel("background_not_configured")).toBe(BACKGROUND_NOT_CONFIGURED_LABEL);
  });

  it("does not invent a label for an unknown mode", () => {
    expect(executionLabel("something_else")).toBe("Unknown mode");
  });
});

describe("connectionLabel (E.20)", () => {
  it("is Connected for an active session with a fresh heartbeat, no lease and no failed attempt", () => {
    expect(connectionLabel(idle)).toBe("Connected");
  });

  it("is Busy when the agent holds an active lease", () => {
    expect(connectionLabel({ ...idle, busy: true })).toBe("Busy");
  });

  it("is Failed when the agent is idle and its last attempt failed", () => {
    expect(connectionLabel({ ...idle, last_attempt_failed: true })).toBe("Failed");
  });

  it("is Busy, not Failed, while a new attempt runs after a failed one", () => {
    expect(connectionLabel({ ...idle, busy: true, last_attempt_failed: true })).toBe("Busy");
  });

  it("is Disconnected when the heartbeat is stale, even if the session is still active", () => {
    expect(connectionLabel({ ...idle, heartbeat_fresh: false })).toBe("Disconnected");
  });

  it("is Disconnected for a lost or closed session", () => {
    expect(connectionLabel({ ...idle, session_status: "lost" })).toBe("Disconnected");
    expect(connectionLabel({ ...idle, session_status: "closed" })).toBe("Disconnected");
  });

  it("keeps Disconnected over Busy and Failed: a dead session shows no working or failed state", () => {
    expect(connectionLabel({ ...idle, session_status: "lost", busy: true })).toBe("Disconnected");
    expect(connectionLabel({ ...idle, heartbeat_fresh: false, last_attempt_failed: true })).toBe("Disconnected");
  });

  it("is Background Not Configured for a background session, before every other state", () => {
    const background = { ...idle, execution_mode: "background_agent" };
    expect(connectionLabel(background)).toBe(BACKGROUND_NOT_CONFIGURED_LABEL);
    expect(connectionLabel({ ...background, busy: true })).toBe(BACKGROUND_NOT_CONFIGURED_LABEL);
    expect(connectionLabel({ ...background, session_status: "lost" })).toBe(BACKGROUND_NOT_CONFIGURED_LABEL);
    expect(connectionLabel({ ...idle, execution_mode: "manual_ide" })).toBe("Connected");
  });

  it("treats busy and last_attempt_failed as false when they are absent", () => {
    expect(connectionLabel({ session_status: "active", heartbeat_fresh: true })).toBe("Connected");
  });
});

describe("connectionBadgeClass", () => {
  it("maps each label to an existing badge style", () => {
    expect(connectionBadgeClass("Connected")).toBe("badge good");
    expect(connectionBadgeClass("Busy")).toBe("badge working");
    expect(connectionBadgeClass("Failed")).toBe("badge bad");
    expect(connectionBadgeClass("Disconnected")).toBe("badge neutral");
    expect(connectionBadgeClass(BACKGROUND_NOT_CONFIGURED_LABEL)).toBe("badge attention");
  });
});
