// The planned change of one private subnet request (H01). Pure: no network, no React.
// The API computes the plan (api/app/services/subnet_pilot.py). An accepted request adds exactly one aws_subnet and
// changes nothing else. This module only turns that answer into the review row.
import type { ReviewRow } from "@/lib/change-review";

export type PilotPlan = {
  resource_type: string;
  additions: number;
  replacements: number;
  updates: number;
  destroys: number;
  summary: string;
};

// The review row for the planned change. Shown only when the API planned the request.
export function pilotReviewRow(plan: PilotPlan): ReviewRow {
  return { key: "expected-change", label: "Planned change", value: plan.summary };
}

// True only for the one-addition shape the pilot accepts. Anything else must not be shown as the pilot plan.
export function isSingleSubnetAddition(plan: PilotPlan): boolean {
  return plan.resource_type === "aws_subnet" && plan.additions === 1 && plan.replacements === 0 && plan.updates === 0 && plan.destroys === 0;
}
