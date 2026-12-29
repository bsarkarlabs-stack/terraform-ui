"use server";

// Server actions for environment targets and stacks (GAP-2). Server-only.
// The local checks use the same rules as the API. The API decides every permission, every name rule and the stack
// folder check against the verified source. Each action returns a fixed message, or the API's refusal reason for
// one field, and field names.
import { postStack, postTarget, type StackIn, type TargetIn } from "../api/targets";
import {
  validateEnvironmentTarget,
  validateStack,
  type StackFormInput,
  type TargetFormInput,
} from "../target-stack-form";
import { explainFailure, fail, type ManageResult } from "./result";

// Form-level wording for a duplicate in the project (the API answers 409). Shown above the form, not on one field.
// Not exported: a "use server" module may export only async functions.
const TARGET_DUPLICATE_TEXT =
  "An environment target with this name already exists in this project. Choose another name.";
const STACK_DUPLICATE_TEXT = "A stack for this environment target and folder already exists in this project.";

export async function createTargetAction(input: TargetFormInput & { slug: string }): Promise<ManageResult> {
  const fields = validateEnvironmentTarget(input);
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const body: TargetIn = {
    label: input.label.trim(),
    aws_account_label: input.awsAccountLabel.trim(),
    environment: input.environment,
    region_label: input.regionLabel.trim(),
    branch: input.branch.trim() || "main",
    state_key_ref: input.stateKeyRef.trim() || null,
  };
  // GAP-1: POST /api/v1/projects/{slug}/targets (admin only). The API decides the name rule and the duplicate.
  const saved = await postTarget(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding an environment target", TARGET_DUPLICATE_TEXT);
}

export async function createStackAction(input: StackFormInput & { slug: string }): Promise<ManageResult> {
  const fields = validateStack(input);
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const body: StackIn = {
    target_key: input.targetKey.trim(),
    source_dir: input.sourceDir.trim(),
    state_key_ref: input.stateKeyRef.trim() || null,
  };
  // GAP-1: POST /api/v1/projects/{slug}/stacks (admin only). The API checks the folder against the verified source.
  const saved = await postStack(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding a stack", STACK_DUPLICATE_TEXT);
}
