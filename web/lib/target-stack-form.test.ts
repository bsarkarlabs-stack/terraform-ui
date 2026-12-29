import { describe, expect, it } from "vitest";
import { REFERENCE_REFUSAL } from "./reference-rules";
import {
  isEnvironment,
  isPlainBranch,
  isSourceDir,
  isTargetKey,
  validateEnvironmentTarget,
  validateStack,
  type StackFormInput,
  type TargetFormInput,
} from "./target-stack-form";

// Fixture values only. The 12-digit value is a placeholder of ones, not an account.
const FAKE_ACCOUNT_ID = "1".repeat(12);

const validTarget: TargetFormInput = {
  key: "uat-network",
  label: "UAT network",
  awsAccountLabel: "uat-account",
  environment: "uat",
  regionLabel: "eu-west-2",
  branch: "main",
};

const validStack: StackFormInput = {
  targetKey: "uat-network",
  sourceDir: "stacks/network",
  repositoryLabel: "",
  stateKeyRef: "",
};

describe("environment target rules (GAP-2)", () => {
  it("accepts a complete valid target", () => {
    expect(validateEnvironmentTarget(validTarget)).toEqual({});
  });

  it("the target has no state key field: the state key is not a target input any more", () => {
    expect(Object.keys(validTarget)).not.toContain("stateKeyRef");
  });

  it.each(["a", "uat-network", "net-2", "x".repeat(63), "9lives"])("accepts the target key %j", (key) => {
    expect(isTargetKey(key)).toBe(true);
    expect(validateEnvironmentTarget({ ...validTarget, key })).toEqual({});
  });

  it.each(["", "UAT", "uat_network", "-uat", "uat network", "a/b", "x".repeat(64), "ünicode"])(
    "refuses the target key %j next to its field",
    (key) => {
      expect(isTargetKey(key)).toBe(false);
      expect(validateEnvironmentTarget({ ...validTarget, key })).toHaveProperty("key");
    },
  );

  it("never derives the key from the label: an empty key is refused even with a label", () => {
    expect(validateEnvironmentTarget({ ...validTarget, key: "", label: "UAT network" })).toHaveProperty("key");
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

  it("the ARN and account ID rules now apply to the stack reference fields, not the target", () => {
    expect(validateStack({ ...validStack, stateKeyRef: FAKE_ACCOUNT_ID })).toEqual({ state_key_ref: REFERENCE_REFUSAL });
    expect(validateStack({ ...validStack, repositoryLabel: `arn:aws:s3:::${FAKE_ACCOUNT_ID}` })).toEqual({
      repository_label: REFERENCE_REFUSAL,
    });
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
    expect(validateStack({ ...validStack, targetKey: "" })).toEqual({ target_key: "Choose an environment target." });
    expect(validateStack({ ...validStack, sourceDir: "../x" })).toEqual({
      source_dir: "Use a folder inside the source, such as stacks/network.",
    });
  });

  it("accepts a complete stack, with the optional reference names empty", () => {
    expect(validateStack(validStack)).toEqual({});
  });

  it("accepts a stack with a repository and a state key reference", () => {
    expect(validateStack({ ...validStack, repositoryLabel: "platform-terraform", stateKeyRef: "uat/network" })).toEqual({});
  });

  it("refuses an over-long state key reference", () => {
    expect(validateStack({ ...validStack, stateKeyRef: "k".repeat(121) })).toHaveProperty("state_key_ref");
  });

  it("has no name field: the identity is (target, folder)", () => {
    expect(Object.keys(validStack)).not.toContain("name");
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
