"use server";

// Checks and submits one security group through the platform API (A02). The API applies the rules.
import { createSecurityGroupRequest, validateSecurityGroup, type SecurityGroupIn } from "../../../lib/api/security-groups";
import {
  KEY_PATTERN,
  checkOutcome,
  submitOutcome,
  summaryError,
  type FormCheck,
  type SubmitResult,
} from "../../../lib/network-submit";

export async function checkSecurityGroupAction(slug: string, body: SecurityGroupIn): Promise<FormCheck> {
  return checkOutcome(await validateSecurityGroup(slug, body));
}

export async function submitSecurityGroupAction(
  slug: string,
  body: SecurityGroupIn,
  summary: string,
  idempotencyKey: string,
): Promise<SubmitResult> {
  if (!KEY_PATTERN.test(idempotencyKey)) {
    return { ok: false, message: "The form could not be sent. Reload the page and try again.", fields: {} };
  }
  const problem = summaryError(summary);
  if (problem) return { ok: false, message: "Fix the highlighted fields.", fields: { summary: problem } };
  return submitOutcome(
    slug,
    await createSecurityGroupRequest(slug, { ...body, summary: summary.trim() }, idempotencyKey),
  );
}
