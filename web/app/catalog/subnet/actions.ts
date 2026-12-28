"use server";

// Checks one subnet against the platform API (C9-1). The API applies the rules; this only passes the answer back.
import { validateSubnetRequest, type SubnetValidateIn } from "@/lib/api/subnets";

export type SubnetCheck =
  | { status: "valid" }
  | { status: "invalid"; errors: Record<string, string> }
  | { status: "unavailable"; message: string };

export async function checkSubnetAction(slug: string, body: SubnetValidateIn): Promise<SubnetCheck> {
  const result = await validateSubnetRequest(slug, body);
  if (result.ok) return result.data.valid ? { status: "valid" } : { status: "invalid", errors: result.data.errors };
  if (result.kind === "invalid" && result.fields) return { status: "invalid", errors: result.fields };
  if (result.kind === "not_found") return { status: "unavailable", message: "This VPC is not available to you for this target." };
  return { status: "unavailable", message: "The check could not be done. Try again in a moment." };
}
