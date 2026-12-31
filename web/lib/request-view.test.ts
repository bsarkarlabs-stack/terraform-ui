import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { PROGRESS_PATH, REQUEST_STATES, operationLabel, stateLabel, stateNote, stateTone } from "./request-view";
import { stateFilter } from "./page-helpers";

// The domain is the source: the portal's state list is compared with api/app/domain/request_state.py.
function domainStates(): string[] {
  const source = readFileSync(join(__dirname, "..", "..", "api", "app", "domain", "request_state.py"), "utf8");
  const block = /class RequestState\(StrEnum\):([\s\S]*?)\nclass /.exec(source);
  if (!block) throw new Error("RequestState not found in request_state.py");
  return [...block[1].matchAll(/=\s*"(\w+)"/g)].map((m) => m[1]);
}

// Review item 8: the states are the domain's. No other state name is styled.
describe("request states", () => {
  it("lists exactly the domain states", () => {
    expect([...REQUEST_STATES].sort()).toEqual(domainStates().sort());
  });

  it("gives every domain state a label and a tone", () => {
    const expected: Record<string, [string, string]> = {
      Pending: ["Pending", "neutral"],
      Claimed: ["Claimed", "working"],
      CodeReady: ["Code ready", "working"],
      NeedsCorrection: ["Needs correction", "attention"],
      Validated: ["Validated", "good"],
      CodeCommitted: ["Code committed", "working"],
      Planning: ["Planning", "working"],
      AwaitingApproval: ["Awaiting approval", "attention"],
      Applying: ["Applying", "working"],
      Verifying: ["Verifying", "working"],
      Completed: ["Completed", "good"],
      Failed: ["Failed", "bad"],
      Rejected: ["Rejected", "bad"],
    };
    expect(Object.fromEntries(REQUEST_STATES.map((s) => [s, [stateLabel(s), stateTone(s)]]))).toEqual(expected);
  });

  it("shows an unknown state as it is, in the neutral style", () => {
    for (const state of ["SomeFutureState", "Released", "toString"]) {
      expect(stateLabel(state)).toBe(state);
      expect(stateTone(state)).toBe("neutral");
      expect(stateNote(state)).toBeNull();
    }
  });

  it("orders the main path to Completed without the failure states", () => {
    expect(PROGRESS_PATH).toEqual([
      "Pending",
      "Claimed",
      "CodeReady",
      "Validated",
      "CodeCommitted",
      "Planning",
      "AwaitingApproval",
      "Applying",
      "Verifying",
      "Completed",
    ]);
  });

  it("says what can happen after NeedsCorrection: an agent claims it again, or it is rejected", () => {
    expect(stateNote("NeedsCorrection")).toContain("claim it again");
    expect(stateNote("NeedsCorrection")).toContain("rejected");
  });

  it("accepts every domain state as a list filter and refuses others", () => {
    for (const state of REQUEST_STATES) expect(stateFilter(state)).toBe(state);
    expect(stateFilter("Released")).toBeUndefined();
  });
});


describe("operationLabel (A01)", () => {
  it("shows create and modify with a capital first letter", () => {
    expect(operationLabel("create")).toBe("Create");
    expect(operationLabel("modify")).toBe("Modify");
  });

  it("shows an unknown operation as the API sent it", () => {
    expect(operationLabel("destroy")).toBe("destroy");
  });
});
