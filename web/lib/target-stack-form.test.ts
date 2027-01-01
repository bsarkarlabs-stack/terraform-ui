import { describe, expect, it } from "vitest";
import { REFERENCE_REFUSAL } from "./reference-rules";
import {
  DUPLICATE_STACK,
  DUPLICATE_STATE_KEY,
  DUPLICATE_TARGET_KEY,
  ENVIRONMENT_MISMATCH,
  MISSING_PAIR,
  STACK_DEPENDENCY_CYCLE,
  STACK_DEPENDENCY_FORMAT,
  WRONG_TARGET,
  availableAccountPairs,
  environmentsForAccount,
  environmentType,
  isEnvironment,
  isPlainBranch,
  isSourceDir,
  isTargetKey,
  validateEnvironmentTarget,
  validateStack,
  type AccountPair,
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
  dependsOn: "",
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
    expect(validateEnvironmentTarget({ ...validTarget, environment: "sandbox" })).toHaveProperty("environment");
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
  it("knows the environment types, and reads the legacy other as custom", () => {
    expect(["dev", "qa", "staging", "uat", "production", "custom"].every(isEnvironment)).toBe(true);
    expect(isEnvironment("sandbox")).toBe(false);
    expect(environmentType("other")).toBe("custom");
    expect(isEnvironment("other")).toBe(false);
  });

  it("accepts a plain branch name", () => {
    expect(isPlainBranch("feature/net-2")).toBe(true);
  });
});

const uatAccount: AccountPair = { label: "uat-account", environment: "uat", status: "active", connection_status: "unverified" };

describe("K02 target pairs, duplicates and mismatch", () => {
  it("offers only the selected account environment, so a uat account does not list production", () => {
    expect(environmentsForAccount(uatAccount)).toEqual(["uat"]);
    expect(environmentsForAccount(uatAccount)).not.toContain("production");
  });

  it("keeps an unverified active account available, and drops a failed or disabled one", () => {
    expect(availableAccountPairs([uatAccount])).toEqual([uatAccount]);
    expect(availableAccountPairs([{ ...uatAccount, connection_status: "failed" }])).toEqual([]);
    expect(availableAccountPairs([{ ...uatAccount, status: "disabled" }])).toEqual([]);
  });

  it("refuses a missing pair and a uat account with production, on the matching field", () => {
    expect(
      validateEnvironmentTarget(validTarget, { accounts: [{ ...uatAccount, connection_status: "failed" }] }),
    ).toHaveProperty("aws_account_label", MISSING_PAIR);
    expect(validateEnvironmentTarget({ ...validTarget, environment: "production" }, { accounts: [uatAccount] })).toEqual({
      environment: ENVIRONMENT_MISMATCH,
    });
  });

  it("refuses a duplicate target key before submit", () => {
    expect(validateEnvironmentTarget(validTarget, { existingKeys: ["uat-network"] })).toEqual({
      key: DUPLICATE_TARGET_KEY,
    });
  });

  it("accepts a matching uat pair", () => {
    expect(validateEnvironmentTarget(validTarget, { accounts: [uatAccount], existingKeys: [] })).toEqual({});
  });
});

describe("K02 stack target, duplicate backend key and dependency cycle", () => {
  it("refuses a target that is not in the project", () => {
    expect(validateStack(validStack, { targetKeys: ["other-target"] })).toEqual({ target_key: WRONG_TARGET });
  });

  it("refuses a duplicate target and folder, and a duplicate state key reference", () => {
    const existing = [{ target_key: "uat-network", source_dir: "stacks/network", state_key_ref: "uat/network" }];
    expect(validateStack(validStack, { existingStacks: existing })).toEqual({ source_dir: DUPLICATE_STACK });
    expect(validateStack({ ...validStack, sourceDir: "stacks/other", stateKeyRef: "uat/network" }, { existingStacks: existing })).toEqual({
      state_key_ref: DUPLICATE_STATE_KEY,
    });
  });

  it("accepts a dependency on another stack", () => {
    expect(validateStack({ ...validStack, dependsOn: "uat-network:stacks/app" })).toEqual({});
  });

  it("refuses a badly formed dependency and a self dependency", () => {
    expect(validateStack({ ...validStack, dependsOn: "stacks/app" })).toEqual({ depends_on: STACK_DEPENDENCY_FORMAT });
    expect(validateStack({ ...validStack, dependsOn: "uat-network:stacks/network" })).toEqual({
      depends_on: STACK_DEPENDENCY_CYCLE,
    });
  });

  it("refuses a cyclic dependency before submit", () => {
    const existing = [
      { target_key: "uat-network", source_dir: "stacks/app", state_key_ref: null, depends_on: "uat-network:stacks/network" },
    ];
    expect(
      validateStack({ ...validStack, dependsOn: "uat-network:stacks/app" }, { existingStacks: existing }),
    ).toEqual({ depends_on: STACK_DEPENDENCY_CYCLE });
  });
});
