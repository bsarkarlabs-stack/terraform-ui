"use server";

// Asks the platform API for the planned change of one accepted subnet request (H01). Server-only.
// The API answers 404 while the subnet_pilot flag is off. The form then shows no planned change.
import { apiPost, segment } from "../../lib/api/client";
import { validationFromFailure, type SubnetValidateIn } from "../../lib/api/subnets";
import type { PilotPlan } from "./subnet-pilot-plan";

export type PilotAnswer =
  | { status: "off" }
  | { status: "planned"; plan: PilotPlan }
  | { status: "refused"; errors: Record<string, string> }
  | { status: "unavailable" };

type PilotPlanBody = { valid: boolean; errors: Record<string, string>; plan: PilotPlan | null };

export async function planSubnetPilotAction(slug: string, body: SubnetValidateIn): Promise<PilotAnswer> {
  const result = await apiPost<PilotPlanBody>(`/api/v1/projects/${segment(slug)}/subnets/pilot/plan`, body);
  if (result.ok) {
    return result.data.plan ? { status: "planned", plan: result.data.plan } : { status: "refused", errors: result.data.errors };
  }
  if (result.kind === "not_found") return { status: "off" };
  const refused = validationFromFailure(result);
  if (refused) return { status: "refused", errors: refused.errors };
  return { status: "unavailable" };
}
