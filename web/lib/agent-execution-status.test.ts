import { describe, expect, it } from "vitest";
import { connectionLabel } from "../components/agent-status";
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
  status_label: "connected",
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
        status_label: "connected",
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
    for (const status_label of ["background_not_configured", "connected", "busy", "disconnected", "ended"]) {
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
      status_label: "connected",
      source: "cursor_manual",
      last_heartbeat_at: "2026-12-29T10:00:00Z",
      heartbeat_fresh: true,
    };
    expect(agentExecutionStatus(agent)).toBe("Connected");
  });
});

describe("Busy and Failed (E.20-1)", () => {
  it("Busy: the API says busy for a live session with a lease, also after a failed attempt", () => {
    expect(agentExecutionStatus({ ...live, status_label: "busy" })).toBe("Busy");
    expect(agentExecutionStatus({ ...live, status_label: "busy", last_attempt_failed: true })).toBe("Busy");
  });

  it("Failed: a connected session whose last attempt failed", () => {
    expect(agentExecutionStatus({ ...live, last_attempt_failed: true })).toBe("Failed");
    expect(agentExecutionStatus({ ...live, last_attempt_failed: false })).toBe("Connected");
  });

  it("a dead session is never Busy or Failed", () => {
    expect(agentExecutionStatus({ ...live, status_label: "busy", heartbeat_fresh: false })).toBe("Disconnected");
    expect(
      agentExecutionStatus({ ...live, session_status: "lost", status_label: "disconnected", last_attempt_failed: true }),
    ).toBe("Disconnected");
  });

  it("the label the API sent before E.20-1 is not known any more", () => {
    expect(agentExecutionStatus({ ...live, status_label: "active" })).toBe(UNKNOWN_EXECUTION_STATUS);
  });
});

// The rows the API can send, with the label _status_label gives each one (api/app/routers/platform_api.py). The two
// web rules must name a live, lost or background session the same way.
describe("the agent list and the session table agree with the API's status_label", () => {
  const rows = [
    { mode: "manual_ide", session: "active", fresh: true, busy: false, failed: false, api: "connected", shown: "Connected" },
    { mode: "manual_ide", session: "active", fresh: true, busy: true, failed: false, api: "busy", shown: "Busy" },
    { mode: "manual_ide", session: "active", fresh: true, busy: true, failed: true, api: "busy", shown: "Busy" },
    { mode: "manual_ide", session: "active", fresh: true, busy: false, failed: true, api: "connected", shown: "Failed" },
    { mode: "manual_ide", session: "active", fresh: false, busy: true, failed: false, api: "disconnected", shown: "Disconnected" },
    { mode: "manual_ide", session: "lost", fresh: false, busy: true, failed: true, api: "disconnected", shown: "Disconnected" },
    { mode: "background_agent", session: "active", fresh: true, busy: true, failed: false, api: "background_not_configured", shown: "Background Not Configured" },
    { mode: "background_agent", session: "lost", fresh: false, busy: false, failed: true, api: "background_not_configured", shown: "Background Not Configured" },
  ];
  for (const row of rows) {
    it(`${row.mode} ${row.session} fresh=${row.fresh} busy=${row.busy} failed=${row.failed} is ${row.shown}`, () => {
      const agent = {
        execution_mode: row.mode,
        session_status: row.session,
        status_label: row.api,
        heartbeat_fresh: row.fresh,
        busy: row.busy,
        last_attempt_failed: row.failed,
      };
      expect(agentExecutionStatus(agent)).toBe(row.shown);
      expect(connectionLabel(agent)).toBe(row.shown);
    });
  }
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

  it("a live label without a fresh-heartbeat value", () => {
    expect(agentExecutionStatus({ ...live, heartbeat_fresh: undefined })).toBe(UNKNOWN_EXECUTION_STATUS);
    expect(agentExecutionStatus({ ...live, heartbeat_fresh: null })).toBe(UNKNOWN_EXECUTION_STATUS);
  });

  it("a live label whose stored session status does not agree", () => {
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
  const statuses = [
    "connected",
    "busy",
    "background_not_configured",
    "active",
    "disconnected",
    "ended",
    "other",
    undefined,
  ];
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
