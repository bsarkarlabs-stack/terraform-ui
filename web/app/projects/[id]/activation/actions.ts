"use server";

// K04 project activation. Server-only. Flag project_activation: the flag is checked here as well as on the API.
import { featureEnabled } from "@/lib/features";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";
import { activateTargets, refusalText, type ActivationResult } from "@/lib/project-activation";

export type ActivationActionResult =
  | { ok: true; data: ActivationResult }
  | Extract<ManageResult, { ok: false }>;

const UNAVAILABLE = "Project activation is not available.";
// A 409 answers two refusals (stale routing, or a target that is not routable). The API's detail is an object, so the
// page cannot tell them apart and shows one message that covers both.
const CONFLICT = "The activation was refused. Review the preview again: the routing may have changed, or a selected target is not routable.";

export async function activateTargetsAction(input: {
  slug: string;
  digest: string;
  targetKeys: string[];
}): Promise<ActivationActionResult> {
  if (!(await featureEnabled("project_activation"))) return fail(UNAVAILABLE);
  const keys = [...new Set(input.targetKeys.map((key) => key.trim()).filter((key) => key !== ""))];
  if (keys.length === 0) return fail("Select at least one routable target.");
  const result = await activateTargets(input.slug, { preview_digest: input.digest, target_keys: keys });
  if (!result.ok) {
    if (result.kind === "conflict") return fail(CONFLICT);
    if (result.kind === "invalid") return fail(refusalText("unknown_target"));
    return explainFailure(result, "activating targets") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: result.data };
}
