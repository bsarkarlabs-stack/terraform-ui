import { describe, expect, it } from "vitest";
import { REFERENCE_REFUSAL } from "./reference-rules";
import {
  isEnvironment,
  isPlainBranch,
  isSourceDir,
  validateEnvironmentTarget,
  validateStack,
  type TargetFormInput,
} from "./target-stack-form";

// Fixture values only. The 12-digit value is a placeholder of ones, not an account.
const FAKE_ACCOUNT_ID = "1".repeat(12);

const validTarget: TargetFormInput = {
  label: "UAT network",
  awsAccountLabel: "uat-account",
  environment: "uat",
  regionLabel: "eu-west-2",
  branch: "main",
  stateKeyRef: "uat/network",
};

describe("environment target rules (GAP-2)", () => {
  it("accepts a complete valid target", () => {
    expect(validateEnvironmentTarget(validTarget)).toEqual({});
  });

  it("refuses an empty or too long label", () => {
    expect(validateEnvironmentTarget({ ...validTarget, label: "   " })).toHaveProperty("label");
    expect(validateEnvironmentTarget({ ...validTarget, label: "x".repeat(121) })).toHaveProperty("label");
    expect(validateEnvironmentTarget({ ...validTarget, label: "x".repeat(120) })).toEqual({});
  });

  it("requires an AWS account reference and a known environment", () => {
    expect(validateEnvironmentTarget({ ...validTarget, awsAccountLabel: "" })).toHaveProperty("aws_account_label");
    expect(validateEnvironmentTarget({ ...validTarget, environment: "dev" })).toHaveProperty("environment");
  });

  it.each(["eu-west-2", "us-east-1", "ap-southeast-2"])("accepts the region %s", (region) => {
    expect(validateEnvironmentTarget({ ...validTarget, regionLabel: region })).toEqual({});
  });

  it.each(["", "EU-WEST-2", "eu-west", "london", "eu-west-2a"])("refuses the region %j", (region) => {
    expect(validateEnvironmentTarget({ ...validTarget, regionLabel: region })).toHaveProperty("region_label");
  });

  it("uses main when the branch is empty", () => {
    expect(validateEnvironmentTarget({ ...validTarget, branch: "" })).toEqual({});
  });

  it.each(["-main", "a..b", "release/", "main."])("refuses the branch %j", (branch) => {
    expect(validateEnvironmentTarget({ ...validTarget, branch })).toHaveProperty("branch");
  });

  it("refuses an ARN or a 12-digit account ID in the state key reference", () => {
    expect(validateEnvironmentTarget({ ...validTarget, stateKeyRef: `arn:aws:s3:::${FAKE_ACCOUNT_ID}` })).toEqual({
      state_key_ref: REFERENCE_REFUSAL,
    });
    expect(validateEnvironmentTarget({ ...validTarget, stateKeyRef: FAKE_ACCOUNT_ID })).toEqual({
      state_key_ref: REFERENCE_REFUSAL,
    });
  });

  it("allows an empty state key reference and refuses one over 120 characters", () => {
    expect(validateEnvironmentTarget({ ...validTarget, stateKeyRef: "" })).toEqual({});
    expect(validateEnvironmentTarget({ ...validTarget, stateKeyRef: "k".repeat(121) })).toHaveProperty("state_key_ref");
  });
});

describe("stack rules (GAP-2)", () => {
  it.each(["stacks/network", "network", "env/uat/vpc_1", "a-b"])("accepts the folder %s", (dir) => {
    expect(isSourceDir(dir)).toBe(true);
  });

  it.each(["", "/abs/path", "../outside", "a/../b", "a/./b", "trailing/", ".hidden", "back\\slash", "C:/x", "a b"])(
    "refuses the folder %j",
    (dir) => {
      expect(isSourceDir(dir)).toBe(false);
    },
  );

  it("requires a target and a folder", () => {
    expect(validateStack({ targetKey: "", sourceDir: "stacks/network", stateKeyRef: "" })).toEqual({
      target_key: "Choose an environment target.",
    });
    expect(validateStack({ targetKey: "uat", sourceDir: "../x", stateKeyRef: "" })).toEqual({
      source_dir: "Use a folder inside the source, such as stacks/network.",
    });
  });

  it("accepts a complete stack", () => {
    expect(validateStack({ targetKey: "uat-network", sourceDir: "stacks/network", stateKeyRef: "" })).toEqual({});
  });
});

describe("environment choice and branch helpers", () => {
  it("knows the four environments only", () => {
    expect(["uat", "staging", "production", "other"].every(isEnvironment)).toBe(true);
    expect(isEnvironment("sandbox")).toBe(false);
  });

  it("accepts a plain branch name", () => {
    expect(isPlainBranch("feature/net-2")).toBe(true);
  });
});
