"use server";

// K03 connection references and simulated tests. Server-only. Flag connection_tests.
import { retryConnection, saveConnection, testConnection, type ConnectionRefOut, type ConnectionTestOut } from "@/lib/api/connections";
import { linkRepositorySource } from "@/lib/api/references";
import { featureEnabled } from "@/lib/features";
import { explainFailure, fail, type ManageResult } from "@/lib/actions/result";

export type ConnectionSaveResult =
  | { ok: true; data: ConnectionRefOut }
  | Extract<ManageResult, { ok: false }>;

export type ConnectionCheckResult =
  | { ok: true; data: ConnectionTestOut }
  | Extract<ManageResult, { ok: false }>;

const UNAVAILABLE = "Connection tests are not available.";

export async function saveConnectionAction(input: {
  slug: string;
  kind: string;
  label: string;
  reference: string;
}): Promise<ConnectionSaveResult> {
  if (!(await featureEnabled("connection_tests"))) return fail(UNAVAILABLE);
  const kind = input.kind.trim();
  const label = input.label.trim();
  const reference = input.reference.trim();
  if (kind === "" || label === "" || reference === "") {
    return fail("Enter a kind, a label and a reference name.");
  }
  const saved = await saveConnection(input.slug, { kind, label, reference });
  if (!saved.ok) {
    if (saved.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(saved, "saving a connection reference") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: saved.data };
}

export async function testConnectionAction(input: {
  slug: string;
  kind: string;
  label: string;
}): Promise<ConnectionCheckResult> {
  if (!(await featureEnabled("connection_tests"))) return fail(UNAVAILABLE);
  const tested = await testConnection(input.slug, { kind: input.kind, label: input.label });
  if (!tested.ok) {
    if (tested.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(tested, "testing a connection") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: tested.data };
}

export async function retryConnectionAction(input: {
  slug: string;
  kind: string;
  label: string;
}): Promise<ConnectionCheckResult> {
  if (!(await featureEnabled("connection_tests"))) return fail(UNAVAILABLE);
  const retried = await retryConnection(input.slug, { kind: input.kind, label: input.label });
  if (!retried.ok) {
    if (retried.kind === "not_found") return fail(UNAVAILABLE);
    return explainFailure(retried, "retrying a connection test") as Extract<ManageResult, { ok: false }>;
  }
  return { ok: true, data: retried.data };
}

// Link a repository reference to a name from the source registry (D6). Admin only on the server.
export async function linkRepositorySourceAction(input: {
  slug: string;
  label: string;
  sourceName: string | null;
}): Promise<{ ok: true } | { ok: false; message: string }> {
  const result = await linkRepositorySource(input.slug, input.label, input.sourceName);
  if (!result.ok) {
    return { ok: false, message: "The source could not be linked. Check that the name is listed for this installation." };
  }
  return { ok: true };
}
