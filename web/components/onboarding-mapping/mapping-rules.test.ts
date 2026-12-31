import { describe, expect, it } from "vitest";
import {
  DEPENDENCY_CYCLE_TEXT,
  mappingIssues,
  mappingReview,
  selectableTargets,
  stacksInCycle,
  type MappingInput,
  type MappingTarget,
} from "./mapping-rules";

const uat: MappingTarget = { key: "uat-network", label: "UAT network", environment: "uat", region_label: "eu-west-2" };
const staging: MappingTarget = { key: "staging-net", label: "Staging", environment: "staging", region_label: "eu-west-2" };
const accounts = [{ label: "uat-account", environment: "uat", status: "active", connection_status: "verified" }];

const base: MappingInput = { targets: [uat], accounts, stacks: [] };

function kinds(input: MappingInput): string[] {
  return mappingIssues(input).map((issue) => issue.kind);
}

describe("mapping rules: positive fixtures", () => {
  it("a complete, consistent mapping has no issues and is ready", () => {
    const input: MappingInput = {
      targets: [uat],
      accounts,
      stacks: [
        { target_key: "uat-network", source_dir: "stacks/network", state_key_ref: "uat-network-state", depends_on: null },
        {
          target_key: "uat-network",
          source_dir: "stacks/app",
          state_key_ref: "uat-app-state",
          depends_on: "uat-network:stacks/network",
        },
      ],
    };
    expect(mappingIssues(input)).toEqual([]);
    expect(mappingReview(input)).toMatchObject({ targets: 1, stacks: 2, ready: true });
  });

  it("selects only targets whose environment has an available account pair", () => {
    expect(selectableTargets({ targets: [uat, staging], accounts, stacks: [] })).toEqual([uat]);
  });

  it("a stack without a state key or dependency is valid", () => {
    expect(kinds({ ...base, stacks: [{ target_key: "uat-network", source_dir: "stacks/vpc", state_key_ref: null }] })).toEqual([]);
  });
});

describe("mapping rules: negative fixtures", () => {
  it("a target whose environment has no available account is a missing pair", () => {
    const input: MappingInput = { targets: [uat, staging], accounts, stacks: [] };
    expect(mappingIssues(input)).toEqual([
      expect.objectContaining({ kind: "missing_pair", subject: "staging-net" }),
    ]);
  });

  it("a failed or inactive account gives no pair, so its target is missing a pair", () => {
    const failed = [{ label: "uat-account", environment: "uat", status: "active", connection_status: "failed" }];
    expect(kinds({ targets: [uat], accounts: failed, stacks: [] })).toEqual(["missing_pair"]);
    expect(selectableTargets({ targets: [uat], accounts: failed, stacks: [] })).toEqual([]);
  });

  it("duplicate target keys are reported for each repeat", () => {
    expect(kinds({ ...base, targets: [uat, { ...uat, label: "again" }] })).toContain("duplicate_target_key");
  });

  it("the same target and folder twice is a duplicate stack", () => {
    const stack = { target_key: "uat-network", source_dir: "stacks/network", state_key_ref: null };
    expect(kinds({ ...base, stacks: [stack, { ...stack, state_key_ref: "other" }] })).toContain("duplicate_stack");
  });

  it("a repeated state key reference is a duplicate backend mapping", () => {
    const stacks = [
      { target_key: "uat-network", source_dir: "stacks/a", state_key_ref: "shared" },
      { target_key: "uat-network", source_dir: "stacks/b", state_key_ref: "shared" },
    ];
    expect(kinds({ ...base, stacks })).toEqual(["duplicate_state_key"]);
  });

  it("a stack whose target is not in the project is a mismatched target", () => {
    expect(kinds({ ...base, stacks: [{ target_key: "other-project-net", source_dir: "stacks/x", state_key_ref: null }] })).toEqual([
      "mismatched_target",
    ]);
  });

  it("a dependency on a missing stack is reported", () => {
    const stacks = [{ target_key: "uat-network", source_dir: "stacks/app", state_key_ref: null, depends_on: "uat-network:stacks/gone" }];
    expect(kinds({ ...base, stacks })).toEqual(["missing_dependency"]);
  });

  it("a two-stack cycle marks both stacks and is blocking", () => {
    const stacks = [
      { target_key: "uat-network", source_dir: "stacks/a", state_key_ref: null, depends_on: "uat-network:stacks/b" },
      { target_key: "uat-network", source_dir: "stacks/b", state_key_ref: null, depends_on: "uat-network:stacks/a" },
    ];
    const issues = mappingIssues({ ...base, stacks });
    expect(issues.filter((i) => i.kind === "dependency_cycle").map((i) => i.subject).sort()).toEqual([
      "uat-network:stacks/a",
      "uat-network:stacks/b",
    ]);
    expect(issues[0]?.message).toBe(DEPENDENCY_CYCLE_TEXT);
    expect(mappingReview({ ...base, stacks }).ready).toBe(false);
  });

  it("a stack that leads into a cycle is not itself on the cycle", () => {
    const stacks = [
      { target_key: "uat-network", source_dir: "stacks/a", state_key_ref: null, depends_on: "uat-network:stacks/b" },
      { target_key: "uat-network", source_dir: "stacks/b", state_key_ref: null, depends_on: "uat-network:stacks/c" },
      { target_key: "uat-network", source_dir: "stacks/c", state_key_ref: null, depends_on: "uat-network:stacks/b" },
    ];
    const cycle = stacksInCycle(stacks);
    expect([...cycle].sort()).toEqual(["uat-network:stacks/b", "uat-network:stacks/c"]);
    expect(cycle.has("uat-network:stacks/a")).toBe(false);
  });

  it("a self dependency is a cycle", () => {
    const stacks = [{ target_key: "uat-network", source_dir: "stacks/a", state_key_ref: null, depends_on: "uat-network:stacks/a" }];
    expect(kinds({ ...base, stacks })).toEqual(["dependency_cycle"]);
  });
});
