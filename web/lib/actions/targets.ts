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
  const saved = await postTarget(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding an environment target");
}

export async function createStackAction(input: StackFormInput & { slug: string }): Promise<ManageResult> {
  const fields = validateStack(input);
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  const body: StackIn = {
    target_key: input.targetKey.trim(),
    source_dir: input.sourceDir.trim(),
    state_key_ref: input.stateKeyRef.trim() || null,
  };
  const saved = await postStack(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding a stack");
}
