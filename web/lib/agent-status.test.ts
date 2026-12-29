import { describe, expect, it } from "vitest";
import {
  BACKGROUND_NOT_CONFIGURED,
  MANUAL_IDE,
  connectionBadgeClass,
  connectionLabel,
  executionLabel,
} from "./agent-status";

const fresh = { session_status: "active", heartbeat_fresh: true };

describe("executionLabel (E.20)", () => {
  it("shows the stored manual_ide mode as Manual IDE, not the raw value", () => {
    expect(executionLabel("manual_ide")).toBe(MANUAL_IDE);
    expect(executionLabel("manual")).toBe(MANUAL_IDE);
  });

  it("shows background modes as Background Not Configured", () => {
    expect(executionLabel("background")).toBe(BACKGROUND_NOT_CONFIGURED);
    expect(executionLabel("background_not_configured")).toBe(BACKGROUND_NOT_CONFIGURED);
  });

  it("does not invent a label for an unknown mode", () => {
    expect(executionLabel("something_else")).toBe("Unknown mode");
  });
});

describe("connectionLabel (E.20)", () => {
  it("is Connected for an active session with a fresh heartbeat and no lease", () => {
    expect(connectionLabel(fresh)).toBe("Connected");
  });

  it("is Busy when the agent holds an active lease", () => {
    expect(connectionLabel(fresh, true)).toBe("Busy");
  });

  it("is Disconnected when the heartbeat is stale, even if the session is still active", () => {
    expect(connectionLabel({ session_status: "active", heartbeat_fresh: false })).toBe("Disconnected");
  });

  it("is Disconnected for a lost or closed session", () => {
    expect(connectionLabel({ session_status: "lost", heartbeat_fresh: true })).toBe("Disconnected");
    expect(connectionLabel({ session_status: "closed", heartbeat_fresh: true })).toBe("Disconnected");
  });

  it("keeps Disconnected over Busy: a lost session is never shown as busy", () => {
    expect(connectionLabel({ session_status: "lost", heartbeat_fresh: true }, true)).toBe("Disconnected");
  });
});

describe("connectionBadgeClass", () => {
  it("maps each label to an existing badge style", () => {
    expect(connectionBadgeClass("Connected")).toBe("badge good");
    expect(connectionBadgeClass("Busy")).toBe("badge working");
    expect(connectionBadgeClass("Disconnected")).toBe("badge neutral");
  });
});
