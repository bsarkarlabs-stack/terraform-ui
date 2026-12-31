// The expected change of one private subnet request (H01). Pure: no network, no React.
// It mirrors api/app/services/subnet_pilot.py: an accepted request adds exactly one aws_subnet and changes nothing else.
// The API decides; this text only tells the reviewer what the accepted request will do.
import type { ReviewRow } from "@/lib/change-review";

export type PilotExpectedChange = {
  resourceType: "aws_subnet";
  additions: 1;
  replacements: 0;
  updates: 0;
  destroys: 0;
};

export const PILOT_EXPECTED_CHANGE: PilotExpectedChange = {
  resourceType: "aws_subnet",
  additions: 1,
  replacements: 0,
  updates: 0,
  destroys: 0,
};

export function pilotExpectedSummary(change: PilotExpectedChange = PILOT_EXPECTED_CHANGE): string {
  return `${change.additions} addition: ${change.resourceType}. ${change.replacements} replacements, ${change.updates} updates, ${change.destroys} destroys.`;
}

// The review row for the expected change. Shown only for a request the platform has accepted.
export function pilotReviewRow(change: PilotExpectedChange = PILOT_EXPECTED_CHANGE): ReviewRow {
  return { key: "expected-change", label: "Expected change", value: pilotExpectedSummary(change) };
}
