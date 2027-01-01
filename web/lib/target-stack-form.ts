// Rules for the environment target and stack forms (GAP-2). Pure: no network, no React.
// The same rules as the API, so the browser refuses what the API would refuse:
// - key: the client-supplied target key, pattern ^[a-z0-9][a-z0-9-]{0,62}$ (GAP-1 contract; never derived from the label);
// - region: validate_region in api/app/integrations/aws_discovery.py;
// - branch: check_default_branch in api/app/discovery/config.py;
// - reference fields: referenceRefusal in ./reference-rules (no ARN, no 12-digit account ID).
// The API still decides: it checks the stack folder against the verified source, the project role, uniqueness and
// the reference names. The browser sends no field the API does not accept (no state key on a target).

import { referenceRefusal } from "./reference-rules";

// Environment TYPES (api/app/domain/environment_types.py). The legacy value "other" is still accepted from older rows and
// reads as "custom": environmentType() maps it, and the target always takes the type.
export const ENVIRONMENTS = ["dev", "qa", "staging", "uat", "production", "custom"] as const;
export type Environment = (typeof ENVIRONMENTS)[number];
export const LEGACY_ENVIRONMENT = "other";

export const ENVIRONMENT_LABELS: Record<Environment, string> = {
  dev: "Dev",
  qa: "QA",
  staging: "Staging",
  uat: "UAT",
  production: "Production",
  custom: "Custom",
};

// The type a stored or sent environment value names: the legacy "other" reads as "custom".
export function environmentType(value: string): string {
  return value === LEGACY_ENVIRONMENT ? "custom" : value;
}

export const LABEL_MAX = 120;
export const REFERENCE_MAX = 120;
export const SOURCE_DIR_MAX = 200;
export const DEFAULT_BRANCH = "main";

const KEY_PATTERN = /^[a-z0-9][a-z0-9-]{0,62}$/;
const REGION_PATTERN = /^[a-z]{2}(?:-[a-z]+)+-\d{1,2}$/;
const BRANCH_PATTERN = /^[A-Za-z0-9._/-]{1,120}$/;
// A folder inside the source: starts with a letter, digit, underscore or hyphen; no leading dot or slash.
const SOURCE_DIR_PATTERN = /^[A-Za-z0-9_-][A-Za-z0-9._/-]{0,199}$/;

export type FieldErrors = Record<string, string>;

// An AWS account reference as the connections list returns it. Status fields are optional so a caller that only
// knows the label and environment can still be checked for a matching pair.
export type AccountPair = {
  label: string;
  environment: string;
  connection_status?: string;
  status?: string;
};

export type TargetFormInput = {
  key: string;
  label: string;
  awsAccountLabel: string;
  environment: string;
  regionLabel: string;
  branch: string;
};

export type StackFormInput = {
  targetKey: string;
  sourceDir: string;
  repositoryLabel: string;
  stateKeyRef: string;
  dependsOn: string;
};

export type ExistingStack = {
  target_key: string;
  source_dir: string;
  state_key_ref: string | null;
  depends_on?: string | null;
};

export type TargetFormContext = {
  accounts?: AccountPair[];
  existingKeys?: string[];
};

export type StackFormContext = {
  targetKeys?: string[];
  existingStacks?: ExistingStack[];
};

export const ENVIRONMENT_MISMATCH = "Choose the environment of the selected AWS account.";
export const MISSING_PAIR = "Choose a validated AWS account and matching environment.";
export const DUPLICATE_TARGET_KEY =
  "An environment target with this key already exists in this project. Choose another key.";
export const WRONG_TARGET = "Choose an environment target of this project.";
export const DUPLICATE_STACK =
  "A stack for this environment target and folder already exists in this project.";
export const DUPLICATE_STATE_KEY = "A stack with this state key reference already exists in this project.";
export const STACK_DEPENDENCY_CYCLE = "This dependency would create a cycle.";
export const STACK_DEPENDENCY_FORMAT = "Use target-key:source-folder, such as uat-network:stacks/network.";

export function isEnvironment(value: string): value is Environment {
  return (ENVIRONMENTS as readonly string[]).includes(value);
}

// The target key: lowercase letters, digits and hyphens, starting with a letter or digit, at most 63 characters.
export function isTargetKey(key: string): boolean {
  return KEY_PATTERN.test(key);
}

// Mirrors check_default_branch: a plain name, no leading dash, no "..", no trailing "/" or ".".
export function isPlainBranch(branch: string): boolean {
  if (!BRANCH_PATTERN.test(branch)) return false;
  if (branch.startsWith("-") || branch.includes("..")) return false;
  return !(branch.endsWith("/") || branch.endsWith("."));
}

// A folder path relative to the source root: no absolute path, no trailing slash, and no "." or ".." segment.
export function isSourceDir(sourceDir: string): boolean {
  if (!SOURCE_DIR_PATTERN.test(sourceDir) || sourceDir.endsWith("/")) return false;
  return sourceDir.split("/").every((segment) => segment !== "." && segment !== "..");
}

// A reference name (state key or repository label): optional, at most REFERENCE_MAX characters, never an ARN or an ID.
export function referenceNameRefusal(value: string): string | null {
  const trimmed = value.trim();
  if (trimmed === "") return null;
  if (trimmed.length > REFERENCE_MAX) return `Keep the reference name under ${REFERENCE_MAX} characters.`;
  return referenceRefusal(trimmed);
}

// Available for a target: the account is active (or status is omitted) and its connection has not failed.
// "verified" is not required here: accounts are stored as unverified until a later connection test (K03).
export function isAvailableAccount(account: AccountPair): boolean {
  if ((account.status ?? "active") !== "active") return false;
  if (account.connection_status === "failed") return false;
  return account.label.trim() !== "" && isEnvironment(environmentType(account.environment));
}

export function availableAccountPairs(accounts: AccountPair[]): AccountPair[] {
  return accounts.filter(isAvailableAccount);
}

// The environment control offers only the selected account's environment, so a uat account never lists production.
export function environmentsForAccount(account: AccountPair | undefined): Environment[] {
  if (!account || !isAvailableAccount(account)) return [];
  const type = environmentType(account.environment);
  return isEnvironment(type) ? [type] : [];
}

export function validateEnvironmentTarget(input: TargetFormInput, context: TargetFormContext = {}): FieldErrors {
  const fields: FieldErrors = {};
  const key = input.key.trim();
  if (!isTargetKey(key)) fields.key = "Use lowercase letters, digits and hyphens, such as uat-network.";
  else if (context.existingKeys?.includes(key)) fields.key = DUPLICATE_TARGET_KEY;
  const label = input.label.trim();
  if (label === "" || label.length > LABEL_MAX) fields.label = `Enter a label of up to ${LABEL_MAX} characters.`;
  const accountLabel = input.awsAccountLabel.trim();
  if (accountLabel === "") fields.aws_account_label = "Choose an AWS account reference.";
  if (!isEnvironment(input.environment)) fields.environment = "Choose an environment.";
  if (!REGION_PATTERN.test(input.regionLabel.trim())) fields.region_label = "Use an AWS region name, such as eu-west-2.";
  const branch = input.branch.trim() || DEFAULT_BRANCH;
  if (!isPlainBranch(branch)) fields.branch = "Use a plain branch name.";

  if (context.accounts) {
    const available = availableAccountPairs(context.accounts);
    const selected = available.find((account) => account.label === accountLabel);
    if (accountLabel !== "" && !selected) fields.aws_account_label = MISSING_PAIR;
    if (selected && isEnvironment(input.environment) && input.environment !== environmentType(selected.environment)) {
      fields.environment = ENVIRONMENT_MISMATCH;
    }
  }
  return fields;
}

export function validateStack(input: StackFormInput, context: StackFormContext = {}): FieldErrors {
  const fields: FieldErrors = {};
  const targetKey = input.targetKey.trim();
  if (targetKey === "") fields.target_key = "Choose an environment target.";
  else if (context.targetKeys && !context.targetKeys.includes(targetKey)) fields.target_key = WRONG_TARGET;
  const sourceDir = input.sourceDir.trim();
  if (!isSourceDir(sourceDir)) {
    fields.source_dir = "Use a folder inside the source, such as stacks/network.";
  }
  const repositoryRefusal = referenceNameRefusal(input.repositoryLabel);
  if (repositoryRefusal) fields.repository_label = repositoryRefusal;
  const stateKey = input.stateKeyRef.trim();
  const stateRefusal = referenceNameRefusal(input.stateKeyRef);
  if (stateRefusal) fields.state_key_ref = stateRefusal;

  if (context.existingStacks) {
    if (
      targetKey !== "" &&
      isSourceDir(sourceDir) &&
      context.existingStacks.some((stack) => stack.target_key === targetKey && stack.source_dir === sourceDir)
    ) {
      fields.source_dir = DUPLICATE_STACK;
    }
    if (
      stateKey !== "" &&
      !stateRefusal &&
      context.existingStacks.some((stack) => stack.state_key_ref === stateKey)
    ) {
      fields.state_key_ref = DUPLICATE_STATE_KEY;
    }
  }
  const dependsOn = input.dependsOn.trim();
  if (dependsOn !== "") {
    const parsed = parseDependsOn(dependsOn);
    if (!parsed) fields.depends_on = STACK_DEPENDENCY_FORMAT;
    else {
      const selfRef = stackRef(targetKey, sourceDir);
      if (parsed === selfRef) fields.depends_on = STACK_DEPENDENCY_CYCLE;
      else if (context.existingStacks && dependencyCreatesCycle(context.existingStacks, selfRef, parsed)) {
        fields.depends_on = STACK_DEPENDENCY_CYCLE;
      }
    }
  }
  return fields;
}

export function stackRef(targetKey: string, sourceDir: string): string {
  return `${targetKey}:${sourceDir}`;
}

export function parseDependsOn(value: string): string | null {
  const trimmed = value.trim();
  const split = trimmed.indexOf(":");
  if (split <= 0) return null;
  const targetKey = trimmed.slice(0, split);
  const sourceDir = trimmed.slice(split + 1);
  if (!isTargetKey(targetKey) || !isSourceDir(sourceDir)) return null;
  return stackRef(targetKey, sourceDir);
}

export function dependencyCreatesCycle(existing: ExistingStack[], stack: string, dependsOn: string): boolean {
  if (stack === dependsOn) return true;
  const edges = new Map<string, string>();
  for (const row of existing) {
    if (row.depends_on) edges.set(stackRef(row.target_key, row.source_dir), row.depends_on);
  }
  const seen = new Set<string>();
  let current: string | undefined = dependsOn;
  while (current && !seen.has(current)) {
    if (current === stack) return true;
    seen.add(current);
    current = edges.get(current);
  }
  return false;
}
