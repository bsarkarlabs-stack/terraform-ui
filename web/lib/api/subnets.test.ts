import { describe, expect, it } from "vitest";
import { failureFor } from "./client";
import { validationFromFailure } from "./subnets";

// Review item 6: the API answers 400 {valid: false, errors} for a subnet that fails validation. That body is a
// valid=false answer, not a failure. The valid branch is unchanged.
describe("subnet validation answer", () => {
  it("maps the API's 400 body to valid=false with its field messages", () => {
    const failure = failureFor(400, { valid: false, errors: { cidr: "Use a CIDR inside the VPC." } });
    expect(validationFromFailure(failure)).toEqual({ valid: false, errors: { cidr: "Use a CIDR inside the VPC." } });
  });

  it("keeps any other failure as a failure", () => {
    expect(validationFromFailure(failureFor(404, { detail: "VPC not found for this target." }))).toBeNull();
    expect(validationFromFailure(failureFor(403, null))).toBeNull();
    expect(validationFromFailure(failureFor(500, null))).toBeNull();
    // A 400 with no field messages is not a validation answer.
    expect(validationFromFailure(failureFor(400, { detail: "some text" }))).toBeNull();
  });
});
