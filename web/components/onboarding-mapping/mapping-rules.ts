// Mapping rules for the onboarding mapping view (K02). Pure: no network, no React.
// The view shows how environment targets, backends (state key references) and stacks relate, and lists every problem
// the API would refuse. The API still decides; these checks only tell the user what to fix before a save.
import { availableAccountPairs, type AccountPair, type ExistingStack } from "@/lib/target-stack-form";

export type MappingTarget = { key: string; label: string; environment: string; region_label: string };

export type MappingIssueKind =
  | "missing_pair"
  | "duplicate_target_key"
  | "duplicate_stack"
  | "duplicate_state_key"
  | "mismatched_target"
  | "missing_dependency"
  | "dependency_cycle";

export type MappingIssue = { kind: MappingIssueKind; subject: string; message: string };

export type MappingInput = {
  targets: MappingTarget[];
  accounts: AccountPair[];
  stacks: ExistingStack[];
};

export const MISSING_PAIR_TEXT = "No available AWS account has this environment. Add or restore one first.";
export const DUPLICATE_TARGET_TEXT = "Two environment targets use this key. Keys must be unique in the project.";
export const DUPLICATE_STACK_TEXT = "Two stacks use this target and source folder.";
export const DUPLICATE_STATE_TEXT = "Two stacks use this state key reference.";
export const MISMATCHED_TARGET_TEXT = "This stack belongs to a target that is not in this project.";
export const MISSING_DEPENDENCY_TEXT = "This stack depends on a stack that is not in this project.";
export const DEPENDENCY_CYCLE_TEXT = "The stack dependencies form a cycle. Remove one dependency.";

export function stackId(stack: Pick<ExistingStack, "target_key" | "source_dir">): string {
  return `${stack.target_key}:${stack.source_dir}`;
}

// Environments that at least one available AWS account reference offers. A target whose environment is not in this
// set has no validated pair, so it cannot be used for a stack.
export function environmentsWithAvailablePair(accounts: AccountPair[]): Set<string> {
  return new Set(availableAccountPairs(accounts).map((account) => account.environment));
}

// Only targets with a validated available pair can be selected for a new stack.
export function selectableTargets(input: MappingInput): MappingTarget[] {
  const environments = environmentsWithAvailablePair(input.accounts);
  return input.targets.filter((target) => environments.has(target.environment));
}

// Nodes that lie on a dependency loop. Each stack is walked along its depends_on chain; a walk that returns to its
// start is a cycle. A visited set keeps the walk finite even when the data is already broken.
export function stacksInCycle(stacks: ExistingStack[]): Set<string> {
  const edges = new Map<string, string>();
  for (const stack of stacks) if (stack.depends_on) edges.set(stackId(stack), stack.depends_on);
  const inCycle = new Set<string>();
  for (const stack of stacks) {
    const start = stackId(stack);
    const seen = new Set<string>();
    let current: string | undefined = edges.get(start);
    while (current !== undefined && !seen.has(current)) {
      if (current === start) {
        inCycle.add(start);
        break;
      }
      seen.add(current);
      current = edges.get(current);
    }
  }
  return inCycle;
}

export function mappingIssues(input: MappingInput): MappingIssue[] {
  const issues: MappingIssue[] = [];
  const environments = environmentsWithAvailablePair(input.accounts);
  const targetKeys = new Set(input.targets.map((target) => target.key));

  const seenKeys = new Set<string>();
  for (const target of input.targets) {
    if (seenKeys.has(target.key)) {
      issues.push({ kind: "duplicate_target_key", subject: target.key, message: DUPLICATE_TARGET_TEXT });
    }
    seenKeys.add(target.key);
    if (!environments.has(target.environment)) {
      issues.push({ kind: "missing_pair", subject: target.key, message: MISSING_PAIR_TEXT });
    }
  }

  const stackIds = new Set(input.stacks.map(stackId));
  const seenStacks = new Set<string>();
  const seenStates = new Set<string>();
  for (const stack of input.stacks) {
    const id = stackId(stack);
    if (seenStacks.has(id)) issues.push({ kind: "duplicate_stack", subject: id, message: DUPLICATE_STACK_TEXT });
    seenStacks.add(id);
    if (stack.state_key_ref) {
      if (seenStates.has(stack.state_key_ref)) {
        issues.push({ kind: "duplicate_state_key", subject: id, message: DUPLICATE_STATE_TEXT });
      }
      seenStates.add(stack.state_key_ref);
    }
    if (!targetKeys.has(stack.target_key)) {
      issues.push({ kind: "mismatched_target", subject: id, message: MISMATCHED_TARGET_TEXT });
    }
    if (stack.depends_on && !stackIds.has(stack.depends_on)) {
      issues.push({ kind: "missing_dependency", subject: id, message: MISSING_DEPENDENCY_TEXT });
    }
  }
  for (const id of stacksInCycle(input.stacks)) {
    issues.push({ kind: "dependency_cycle", subject: id, message: DEPENDENCY_CYCLE_TEXT });
  }
  return issues;
}

// The review line: how many targets and stacks are mapped, and whether any problem blocks a save.
export function mappingReview(input: MappingInput): { targets: number; stacks: number; issues: MappingIssue[]; ready: boolean } {
  const issues = mappingIssues(input);
  return { targets: input.targets.length, stacks: input.stacks.length, issues, ready: issues.length === 0 };
}
