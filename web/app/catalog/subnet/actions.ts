"use server";

// Checks and submits one subnet through the platform API (C9-1, A02). The API applies the rules.
import { createSubnetRequest, validateSubnetRequest, type SubnetValidateIn } from "../../../lib/api/subnets";
import {
  KEY_PATTERN,
  checkOutcome,
  submitOutcome,
  summaryError,
  type FormCheck,
  type SubmitResult,
} from "../../../lib/network-submit";

export type SubnetCheck = FormCheck;

export async function checkSubnetAction(slug: string, body: SubnetValidateIn): Promise<SubnetCheck> {
  return checkOutcome(await validateSubnetRequest(slug, body));
}

export async function submitSubnetAction(
  slug: string,
  body: SubnetValidateIn,
  summary: string,
  idempotencyKey: string,
): Promise<SubmitResult> {
  if (!KEY_PATTERN.test(idempotencyKey)) {
    return { ok: false, message: "The form could not be sent. Reload the page and try again.", fields: {} };
  }
  const problem = summaryError(summary);
  if (problem) return { ok: false, message: "Fix the highlighted fields.", fields: { summary: problem } };
  return submitOutcome(slug, await createSubnetRequest(slug, { ...body, summary: summary.trim() }, idempotencyKey));
}
