// Rules for the environment target and stack forms (GAP-2). Pure: no network, no React.
// The same rules as the API, so the browser refuses what the API would refuse:
// - key: the client-supplied target key, pattern ^[a-z0-9][a-z0-9-]{0,62}$ (GAP-1 contract; never derived from the label);
// - region: validate_region in api/app/integrations/aws_discovery.py;
// - branch: check_default_branch in api/app/discovery/config.py;
// - reference fields: referenceRefusal in ./reference-rules (no ARN, no 12-digit account ID).
// The API still decides: it checks the stack folder against the verified source, the project role, uniqueness and
// the reference names. The browser sends no field the API does not accept (no state key on a target).

import { referenceRefusal } from "./reference-rules";

export const ENVIRONMENTS = ["uat", "staging", "production", "other"] as const;
export type Environment = (typeof ENVIRONMENTS)[number];

export const ENVIRONMENT_LABELS: Record<Environment, string> = {
  uat: "UAT",
  staging: "Staging",
  production: "Production",
  other: "Other",
};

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
};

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

export function validateEnvironmentTarget(input: TargetFormInput): FieldErrors {
  const fields: FieldErrors = {};
  const key = input.key.trim();
  if (!isTargetKey(key)) fields.key = "Use lowercase letters, digits and hyphens, such as uat-network.";
  const label = input.label.trim();
  if (label === "" || label.length > LABEL_MAX) fields.label = `Enter a label of up to ${LABEL_MAX} characters.`;
  if (input.awsAccountLabel.trim() === "") fields.aws_account_label = "Choose an AWS account reference.";
  if (!isEnvironment(input.environment)) fields.environment = "Choose an environment.";
  if (!REGION_PATTERN.test(input.regionLabel.trim())) fields.region_label = "Use an AWS region name, such as eu-west-2.";
  const branch = input.branch.trim() || DEFAULT_BRANCH;
  if (!isPlainBranch(branch)) fields.branch = "Use a plain branch name.";
  return fields;
}

export function validateStack(input: StackFormInput): FieldErrors {
  const fields: FieldErrors = {};
  if (input.targetKey.trim() === "") fields.target_key = "Choose an environment target.";
  if (!isSourceDir(input.sourceDir.trim())) {
    fields.source_dir = "Use a folder inside the source, such as stacks/network.";
  }
  const repositoryRefusal = referenceNameRefusal(input.repositoryLabel);
  if (repositoryRefusal) fields.repository_label = repositoryRefusal;
  const stateRefusal = referenceNameRefusal(input.stateKeyRef);
  if (stateRefusal) fields.state_key_ref = stateRefusal;
  return fields;
}
