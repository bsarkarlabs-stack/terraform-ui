import { describe, expect, it } from "vitest";
import { REFERENCE_REFUSAL, ROLE_REF_FORMAT_REFUSAL, referenceRefusal, roleRefRefusal } from "./reference-rules";

// Fixture values only. The 12-digit numbers are fake and never a real account.
const FAKE_ACCOUNT_ID = "1".repeat(12);
const FAKE_ARN = `arn:aws:iam::${FAKE_ACCOUNT_ID}:role/example`;

describe("role reference rules (GAP-3, UI part)", () => {
  it("accepts a short reference name", () => {
    expect(roleRefRefusal("uat-read-only")).toBeNull();
    expect(roleRefRefusal("a")).toBeNull();
  });

  it("accepts an empty value, because no role reference is set", () => {
    expect(roleRefRefusal("")).toBeNull();
    expect(roleRefRefusal("   ")).toBeNull();
  });

  it("refuses an ARN with the API's reference refusal text", () => {
    expect(roleRefRefusal(FAKE_ARN)).toBe(REFERENCE_REFUSAL);
    expect(roleRefRefusal("ARN:aws:iam::x")).toBe(REFERENCE_REFUSAL);
  });

  it("refuses a 12-digit account ID anywhere in the value", () => {
    expect(roleRefRefusal(FAKE_ACCOUNT_ID)).toBe(REFERENCE_REFUSAL);
    expect(roleRefRefusal(`role-${FAKE_ACCOUNT_ID}`)).toBe(REFERENCE_REFUSAL);
  });

  it("refuses a name that is not a short lowercase reference", () => {
    expect(roleRefRefusal("Upper-Case")).toBe(ROLE_REF_FORMAT_REFUSAL);
    expect(roleRefRefusal("-leading-dash")).toBe(ROLE_REF_FORMAT_REFUSAL);
    expect(roleRefRefusal("has space")).toBe(ROLE_REF_FORMAT_REFUSAL);
    expect(roleRefRefusal("a".repeat(64))).toBe(ROLE_REF_FORMAT_REFUSAL);
  });

  it("accepts exactly 63 characters", () => {
    expect(roleRefRefusal("a".repeat(63))).toBeNull();
  });

  it("trims surrounding spaces before checking", () => {
    expect(roleRefRefusal("  uat-read-only  ")).toBeNull();
  });
});

describe("reference field rules (state key and other references)", () => {
  it("refuses an ARN and an account ID but allows a plain name", () => {
    expect(referenceRefusal(FAKE_ARN)).toBe(REFERENCE_REFUSAL);
    expect(referenceRefusal(FAKE_ACCOUNT_ID)).toBe(REFERENCE_REFUSAL);
    expect(referenceRefusal("uat/network.tfstate")).toBeNull();
  });
});
