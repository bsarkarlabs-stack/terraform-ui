import { describe, expect, it } from "vitest";
import type { AgentOut } from "./api/types";
import {
  agentExecutionStatus,
  type AgentStatusFields,
  EXECUTION_STATUS_LABELS,
  executionLabel,
  executionStatusBadgeClass,
  type ExecutionStatusView,
  UNKNOWN_EXECUTION_STATUS,
} from "./agent-execution-status";

// A manual session that is live: the API's own shape for an active, fresh session.
const live: AgentStatusFields = {
  execution_mode: "manual_ide",
  session_status: "active",
  status_label: "active",
  heartbeat_fresh: true,
};

describe("execution status label set (E20-1)", () => {
  it("has exactly the six labels in the requirement", () => {
    expect([...EXECUTION_STATUS_LABELS]).toEqual([
      "Manual IDE",
      "Background Not Configured",
      "Connected",
      "Busy",
      "Disconnected",
      "Failed",
    ]);
  });
});

describe("agentExecutionStatus: labels produced from the fields the API returns", () => {
  it("Connected: an active manual session with a fresh heartbeat", () => {
    expect(agentExecutionStatus(live)).toBe("Connected");
  });

  it("Disconnected: the API marks the session disconnected (lost session)", () => {
    expect(
      agentExecutionStatus({
        execution_mode: "manual_ide",
        session_status: "lost",
        status_label: "disconnected",
        heartbeat_fresh: false,
      }),
    ).toBe("Disconnected");
  });

  it("Disconnected: a session stored as active whose heartbeat went stale", () => {
    expect(
      agentExecutionStatus({
        execution_mode: "manual_ide",
        session_status: "active",
        status_label: "active",
        heartbeat_fresh: false,
      }),
    ).toBe("Disconnected");
    expect(
      agentExecutionStatus({
        execution_mode: "manual_ide",
        session_status: "active",
        status_label: "disconnected",
        heartbeat_fresh: false,
      }),
    ).toBe("Disconnected");
  });

  it("Manual IDE: an ended manual session shows its mode, with no live connection", () => {
    expect(
      agentExecutionStatus({
        execution_mode: "manual_ide",
        session_status: "closed",
        status_label: "ended",
        heartbeat_fresh: false,
      }),
    ).toBe("Manual IDE");
  });

  it("Background Not Configured: a background mode, whatever the session status", () => {
    for (const status_label of ["active", "disconnected", "ended"]) {
      expect(
        agentExecutionStatus({
          execution_mode: "background_agent",
          session_status: "active",
          status_label,
          heartbeat_fresh: true,
        }),
      ).toBe("Background Not Configured");
    }
    expect(agentExecutionStatus({ execution_mode: "background_not_configured" })).toBe("Background Not Configured");
  });

  it("accepts the AgentOut the API returns, as typed", () => {
    const agent: AgentOut = {
      name: "cursor-owner",
      session_id: "s-1",
      execution_mode: "manual_ide",
      session_status: "active",
      status_label: "active",
      source: "cursor_manual",
      last_heartbeat_at: "2026-12-29T10:00:00Z",
      heartbeat_fresh: true,
    };
    expect(agentExecutionStatus(agent)).toBe("Connected");
  });
});

describe("Busy and Failed: labels with no source in the agents API yet", () => {
  it("Busy has its label text, but no combination of the returned fields produces it", () => {
    expect(EXECUTION_STATUS_LABELS).toContain("Busy");
    expect(allOutputs()).not.toContain("Busy");
  });

  it("Failed has its label text, but no combination of the returned fields produces it", () => {
    expect(EXECUTION_STATUS_LABELS).toContain("Failed");
    expect(allOutputs()).not.toContain("Failed");
  });
});

describe("unknown or missing fields show the neutral label, never a guess", () => {
  it("a missing agent", () => {
    expect(agentExecutionStatus(null)).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus(undefined)).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("a missing execution mode", () => {
    expect(agentExecutionStatus({ ...live, execution_mode: undefined })).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus({ ...live, execution_mode: null })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("an unknown execution mode", () => {
    expect(agentExecutionStatus({ ...live, execution_mode: "something_else" })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("a missing or unknown status_label", () => {
    expect(agentExecutionStatus({ ...live, status_label: undefined })).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus({ ...live, status_label: "maybe" })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("an active label without a fresh-heartbeat value", () => {
    expect(agentExecutionStatus({ ...live, heartbeat_fresh: undefined })).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus({ ...live, heartbeat_fresh: null })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("an active label whose stored session status does not agree", () => {
    expect(agentExecutionStatus({ ...live, session_status: "lost" })).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus({ ...live, session_status: undefined })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("the neutral label uses the neutral badge", () => {
    expect(executionStatusBadgeClass(UNKNOWN_EXECUTION_STATUS)).toBe("badge neutral");
  });
});

describe("badge style per label", () => {
  it("maps each label to an existing badge class", () => {
    const expected: Record<ExecutionStatusView, string> = {
      Connected: "badge good",
      Busy: "badge working",
      Failed: "badge bad",
      Disconnected: "badge attention",
      "Background Not Configured": "badge attention",
      "Manual IDE": "badge neutral",
      "Status unknown": "badge neutral",
    };
    for (const [view, cls] of Object.entries(expected)) {
      expect(executionStatusBadgeClass(view as ExecutionStatusView)).toBe(cls);
    }
  });
});

// Every combination of the stored values the API can send, plus the values it does not send. Each output must be one
// of the six labels or the neutral label, and never a label the fields cannot support.
function allOutputs(): ExecutionStatusView[] {
  const modes = ["manual_ide", "manual", "background_agent", "background", "background_not_configured", "other", undefined];
  const statuses = ["active", "disconnected", "ended", "other", undefined];
  const sessions = ["active", "lost", "closed", undefined];
  const fresh = [true, false, undefined];
  const out: ExecutionStatusView[] = [];
  for (const execution_mode of modes) {
    for (const status_label of statuses) {
      for (const session_status of sessions) {
        for (const heartbeat_fresh of fresh) {
          out.push(agentExecutionStatus({ execution_mode, status_label, session_status, heartbeat_fresh }));
        }
      }
    }
  }
  return out;
}

describe("exhaustive field combinations", () => {
  it("every output is one of the labels or the neutral label", () => {
    const allowed: string[] = [...EXECUTION_STATUS_LABELS, UNKNOWN_EXECUTION_STATUS];
    for (const view of allOutputs()) {
      expect(allowed).toContain(view);
    }
  });
});

describe("executionLabel: one mapping for the stored execution mode (review item 10)", () => {
  it("names the manual modes Manual IDE, including the older short form", () => {
    expect(executionLabel("manual_ide")).toBe("Manual IDE");
    expect(executionLabel("manual")).toBe("Manual IDE");
  });

  it("names every background mode the API or the schema uses Background Not Configured", () => {
    for (const mode of ["background_agent", "background", "background_not_configured"]) {
      expect(executionLabel(mode), mode).toBe("Background Not Configured");
    }
  });

  it("shows Unknown mode for any other value, never a guess", () => {
    expect(executionLabel("something_else")).toBe("Unknown mode");
    expect(executionLabel("")).toBe("Unknown mode");
  });
});
