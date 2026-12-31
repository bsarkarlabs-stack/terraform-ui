import { describe, expect, it } from "vitest";
import { PILOT_EXPECTED_CHANGE, pilotExpectedSummary, pilotReviewRow } from "./subnet-pilot-plan";

describe("private subnet pilot: expected change (H01)", () => {
  it("positive: the review row states one addition and no other change", () => {
    expect(pilotReviewRow()).toEqual({
      key: "expected-change",
      label: "Expected change",
      value: "1 addition: aws_subnet. 0 replacements, 0 updates, 0 destroys.",
    });
  });

  it("the expected counts are exactly one addition of aws_subnet", () => {
    expect(PILOT_EXPECTED_CHANGE).toEqual({ resourceType: "aws_subnet", additions: 1, replacements: 0, updates: 0, destroys: 0 });
  });

  it("negative: a change that adds two subnets or replaces one never matches the pilot summary", () => {
    const twoAdditions = pilotExpectedSummary({ ...PILOT_EXPECTED_CHANGE, additions: 2 as 1 });
    const replacement = pilotExpectedSummary({ ...PILOT_EXPECTED_CHANGE, replacements: 1 as 0 });
    expect(twoAdditions).not.toBe(pilotExpectedSummary());
    expect(replacement).not.toBe(pilotExpectedSummary());
  });
});
