// Host checks for the Stage C acceptance helper. TEST-ONLY. Does not start the e2e stack or call Playwright.
// Lives outside e2e/ so vitest collects it (vitest.config.ts excludes e2e/**) and Playwright does not.
import { beforeEach, describe, expect, it, vi } from "vitest";

const { execFileSync } = vi.hoisted(() => ({
  execFileSync: vi.fn(),
}));

vi.mock("node:child_process", () => ({ execFileSync }));

process.env.E2E_PYTHON = "python";

import { simulatedAgent } from "./e2e/acceptance/support";

function lastCallOptions(): Record<string, unknown> {
  const call = execFileSync.mock.calls.at(-1);
  expect(call, "simulatedAgent must spawn the Python driver").toBeDefined();
  return (call?.[2] ?? {}) as Record<string, unknown>;
}

describe("simulatedAgent stdin", () => {
  beforeEach(() => {
    execFileSync.mockReset();
    execFileSync.mockReturnValue('{"code":"REQ-1","state":"Claimed"}\n');
  });

  it("sends one newline on stdin when args start with fail, then parses the JSON reply", () => {
    const reply = simulatedAgent(["fail", "REQ-1"]);
    expect(lastCallOptions().input).toBe("\n");
    expect(reply).toEqual({ code: "REQ-1", state: "Claimed" });
    expect(execFileSync.mock.calls[0]?.[1]).toEqual(["-m", "tests.e2e.simulated_agent", "fail", "REQ-1"]);
  });

  it("keeps claim and submit-diff without stdin, then parses the JSON reply", () => {
    execFileSync.mockReturnValueOnce('{"code":"REQ-1","state":"Claimed","workspace":"ws"}\n');
    expect(simulatedAgent(["claim", "REQ-1"])).toEqual({
      code: "REQ-1",
      state: "Claimed",
      workspace: "ws",
    });
    expect(lastCallOptions().input).toBeUndefined();

    execFileSync.mockReturnValueOnce('{"code":"REQ-1","state":"CodeReady","changed_files":["main.tf"]}\n');
    expect(simulatedAgent(["submit-diff", "REQ-1"])).toEqual({
      code: "REQ-1",
      state: "CodeReady",
      changed_files: ["main.tf"],
    });
    expect(lastCallOptions().input).toBeUndefined();
  });
});
