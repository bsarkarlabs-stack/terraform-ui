"use server";

// H02 EC2 pilot eligibility. Server-only. Flag ec2_pilot: checked here as well as on the API.
import { checkEc2Pilot, type Ec2PilotForm, type Ec2PilotResult } from "@/lib/ec2-pilot";
import { featureEnabled } from "@/lib/features";

export type Ec2PilotActionResult = { ok: true; data: Ec2PilotResult } | { ok: false; message: string };

const UNAVAILABLE = "The EC2 pilot check is not available.";
const FAILED = "The eligibility check could not be run. Check the values and try again.";

export async function checkEc2PilotAction(input: { slug: string; form: Ec2PilotForm }): Promise<Ec2PilotActionResult> {
  if (!(await featureEnabled("ec2_pilot"))) return { ok: false, message: UNAVAILABLE };
  const result = await checkEc2Pilot(input.slug, input.form);
  if (!result.ok) return { ok: false, message: FAILED };
  return { ok: true, data: result.data };
}
