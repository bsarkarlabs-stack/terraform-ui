import { describe, expect, it } from "vitest";
import { stateTone } from "./request-view";

// Review item 8: the states are the domain's (api/app/domain/request_state.py). No other state name is styled.
describe("request state tone", () => {
  it("styles every domain state", () => {
    expect(stateTone("Pending")).toBe("neutral");
    expect(stateTone("Claimed")).toBe("working");
    expect(stateTone("CodeReady")).toBe("working");
    expect(stateTone("NeedsCorrection")).toBe("attention");
    expect(stateTone("Validated")).toBe("good");
    expect(stateTone("Completed")).toBe("good");
    expect(stateTone("Failed")).toBe("bad");
    expect(stateTone("Rejected")).toBe("bad");
  });

  it("shows an unknown state in the neutral style", () => {
    expect(stateTone("SomeFutureState")).toBe("neutral");
  });

  it("no longer styles the states the domain does not have", () => {
    expect(stateTone("Released")).toBe("neutral");
    expect(stateTone("Applying")).toBe("neutral");
    expect(stateTone("AwaitingApproval")).toBe("neutral");
  });
});
