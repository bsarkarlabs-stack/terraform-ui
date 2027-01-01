"use server";

// Client lifecycle (J02) server actions. Server-only. Flag client_lifecycle: checked here as well as on the API.
// The API checks the platform administrator role on every call; a refused caller sees the platform-admin message.
import type { ApiFailure } from "@/lib/api/client";
import { offboardProject, provisionClient } from "@/lib/api/client-lifecycle";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";
import { featureEnabled } from "@/lib/features";
import { offboardFieldError, PLATFORM_ADMIN_ONLY, provisionFieldErrors } from "@/lib/client-lifecycle";

const UNAVAILABLE = "Client lifecycle is not available.";
const SLUG_TAKEN = "A project with this slug already exists.";

export type ClientActionResult =
  | { ok: true; message: string }
  | Extract<ManageResult, { ok: false }>;

function platformFailure(failure: ApiFailure, what: string): Extract<ManageResult, { ok: false }> {
  if (failure.kind === "forbidden") return fail(PLATFORM_ADMIN_ONLY);
  if (failure.kind === "conflict") return fail(SLUG_TAKEN, { slug: "Choose another slug." });
  return explainFailure(failure, what) as Extract<ManageResult, { ok: false }>;
}

export async function provisionClientAction(input: {
  slug: string;
  name: string;
  adminLogin: string;
}): Promise<ClientActionResult> {
  if (!(await featureEnabled("client_lifecycle"))) return fail(UNAVAILABLE);
  const fields = provisionFieldErrors(input);
  if (Object.keys(fields).length > 0) return fail("Check the highlighted fields.", fields);
  const result = await provisionClient({
    slug: input.slug.trim(),
    name: input.name.trim(),
    admin_login: input.adminLogin.trim(),
  });
  if (!result.ok) return platformFailure(result, "provisioning a client");
  return { ok: true, message: `Client ${result.data.slug} is provisioned. Its admin is ${input.adminLogin.trim()}.` };
}

export async function offboardProjectAction(input: {
  slug: string;
  confirmSlug: string;
}): Promise<ClientActionResult> {
  if (!(await featureEnabled("client_lifecycle"))) return fail(UNAVAILABLE);
  const problem = offboardFieldError(input.slug.trim(), input.confirmSlug);
  if (problem) return fail(problem, { confirmSlug: problem });
  const result = await offboardProject(input.slug.trim(), input.confirmSlug.trim());
  if (!result.ok) return platformFailure(result, "archiving this client");
  const { secret_references_revoked: secrets, connection_references_removed: connections } = result.data;
  return {
    ok: true,
    message: `Project ${result.data.slug} is archived. ${secrets} secret reference(s) and ${connections} connection reference(s) were removed. Its history is kept.`,
  };
}
