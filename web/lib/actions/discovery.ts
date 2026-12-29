"use server";

// Starts a discovery run for one target (D.10-2). Server-only: the browser sends the target and the attempt key here,
// and the API decides every permission and every refusal. Only fixed messages go back to the page.
import { startDiscoveryRun } from "@/lib/api/inventory";
import type { ApiFailure } from "@/lib/api/client";

export type DiscoveryRunResult = { ok: true; message: string } | { ok: false; message: string; retryable: boolean };

const TARGET_KEY = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const KEY_PATTERN = /^[A-Za-z0-9-]{8,128}$/;

function explain(failure: ApiFailure): DiscoveryRunResult {
  if (failure.kind === "forbidden") {
    return { ok: false, message: "Your role in this project does not allow starting discovery.", retryable: false };
  }
  if (failure.kind === "not_found") {
    return { ok: false, message: "This target is not available to you.", retryable: false };
  }
  if (failure.kind === "conflict") {
    return {
      ok: false,
      message: "Discovery cannot start for this target. Check that an AWS account is connected to it, then try again.",
      retryable: false,
    };
  }
  if (failure.kind === "invalid") {
    return { ok: false, message: "The platform did not accept this target.", retryable: false };
  }
  return { ok: false, message: "Discovery could not be started. Try again in a moment.", retryable: true };
}

export async function startDiscoveryRunAction(input: {
  slug: string;
  targetKey: string;
  idempotencyKey: string;
}): Promise<DiscoveryRunResult> {
  if (!TARGET_KEY.test(input.targetKey) || !KEY_PATTERN.test(input.idempotencyKey)) {
    return { ok: false, message: "The request could not be sent. Reload the page and try again.", retryable: false };
  }
  const started = await startDiscoveryRun(input.slug, input.targetKey, input.idempotencyKey);
  if (!started.ok) return explain(started);
  return {
    ok: true,
    message: "Discovery has started. The inventory updates here when the run finishes.",
  };
}
