import { describe, expect, it } from "vitest";
import { isSingleSubnetAddition, pilotReviewRow, type PilotPlan } from "./subnet-pilot-plan";

const ONE_ADDITION: PilotPlan = {
  resource_type: "aws_subnet",
  additions: 1,
  replacements: 0,
  updates: 0,
  destroys: 0,
  summary: "1 addition: aws_subnet. 0 replacements, 0 updates, 0 destroys.",
};

describe("private subnet pilot: planned change (H01)", () => {
  it("positive: the review row shows the server's planned change", () => {
    expect(pilotReviewRow(ONE_ADDITION)).toEqual({
      key: "expected-change",
      label: "Planned change",
      value: "1 addition: aws_subnet. 0 replacements, 0 updates, 0 destroys.",
    });
  });

  it("positive: exactly one aws_subnet addition is accepted as the pilot shape", () => {
    expect(isSingleSubnetAddition(ONE_ADDITION)).toBe(true);
  });

  it("negative: two additions, a replacement, an update or another resource type is not the pilot shape", () => {
    expect(isSingleSubnetAddition({ ...ONE_ADDITION, additions: 2 })).toBe(false);
    expect(isSingleSubnetAddition({ ...ONE_ADDITION, replacements: 1 })).toBe(false);
    expect(isSingleSubnetAddition({ ...ONE_ADDITION, updates: 1 })).toBe(false);
    expect(isSingleSubnetAddition({ ...ONE_ADDITION, destroys: 1 })).toBe(false);
    expect(isSingleSubnetAddition({ ...ONE_ADDITION, resource_type: "aws_security_group" })).toBe(false);
  });
});
