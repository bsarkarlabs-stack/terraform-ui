"use server";

// Server actions for environment targets and stacks (GAP-2, K02). Server-only.
// The local checks use the same rules as the API. The API decides every permission, every uniqueness rule and the stack
// folder check against the verified source. Each action returns a fixed message, or the API's refusal reason for
// one field, and field names.
import { getConnections } from "../api/audit-and-connections";
import { listTargets } from "../api/projects";
import { listStacks } from "../api/stacks";
import { postStack, postTarget, type StackIn, type TargetIn } from "../api/targets";
import {
  validateEnvironmentTarget,
  validateStack,
  type StackFormInput,
  type TargetFormInput,
} from "../target-stack-form";
import { explainFailure, fail, type ManageResult } from "./result";

// Form-level wording for a duplicate (the API answers 409 with a plain string). Shown above the form, not on one field.
// Not exported: a "use server" module may export only async functions.
const TARGET_DUPLICATE_TEXT = "An environment target with this key already exists in this project. Choose another key.";
const STACK_DUPLICATE_TEXT =
  "A stack for this environment target and folder, or with this state key reference, already exists in this project.";

export async function createTargetAction(input: TargetFormInput & { slug: string }): Promise<ManageResult> {
  // Pair and duplicate checks use the lists the API already returned for this project. If a list cannot be loaded,
  // the format rules still run and the API decides the rest.
  const [connections, targets] = await Promise.all([getConnections(input.slug), listTargets(input.slug)]);
  const fields = validateEnvironmentTarget(input, {
    accounts: connections.ok ? connections.data.aws_accounts : undefined,
    existingKeys: targets.ok ? targets.data.map((target) => target.key) : undefined,
  });
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  // The key is client-supplied (GAP-1): it is sent as typed, trimmed, and never derived from the label.
  const body: TargetIn = {
    key: input.key.trim(),
    label: input.label.trim(),
    aws_account_label: input.awsAccountLabel.trim(),
    environment: input.environment,
    region_label: input.regionLabel.trim(),
    branch: input.branch.trim() || "main",
  };
  // GAP-1: POST /api/v1/projects/{slug}/targets (admin only). The API decides the key rule, the account reference,
  // the environment match (D-031) and the duplicate. Unknown fields are refused with 422, so no field beyond the
  // body above is sent.
  const saved = await postTarget(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding an environment target", TARGET_DUPLICATE_TEXT);
}

export async function createStackAction(input: StackFormInput & { slug: string }): Promise<ManageResult> {
  const [targets, stacks] = await Promise.all([listTargets(input.slug), listStacks(input.slug)]);
  const fields = validateStack(input, {
    targetKeys: targets.ok ? targets.data.map((target) => target.key) : undefined,
    existingStacks: stacks.ok ? stacks.data : undefined,
  });
  if (Object.keys(fields).length > 0) return fail("Fix the highlighted fields.", fields);

  // A stack has no name: its identity is (target_key, source_dir). Optional reference names are sent as null when empty.
  // There is no dependency field on StackIn, so a cycle is not a value this action can refuse.
  const body: StackIn = {
    target_key: input.targetKey.trim(),
    source_dir: input.sourceDir.trim(),
    repository_label: input.repositoryLabel.trim() || null,
    state_key_ref: input.stateKeyRef.trim() || null,
  };
  // GAP-1: POST /api/v1/projects/{slug}/stacks (admin only). The API checks the folder against the verified source.
  const saved = await postStack(input.slug, body);
  return saved.ok ? { ok: true } : explainFailure(saved, "adding a stack", STACK_DUPLICATE_TEXT);
}
