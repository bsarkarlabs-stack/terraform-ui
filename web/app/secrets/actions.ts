"use server";

// Write-only secret submit. The value is sent once to the API and is never returned to the page.
import { writeSecret } from "@/lib/api/secrets";
import { featureEnabled } from "@/lib/features";

export type SecretWriteResult =
  | { ok: true; fingerprint: string }
  | { ok: false; message: string };

export async function writeSecretAction(input: {
  slug: string;
  reference: string;
  value: string;
}): Promise<SecretWriteResult> {
  if (!(await featureEnabled("secret_input"))) {
    return { ok: false, message: "Secret input is not available." };
  }
  const reference = input.reference.trim();
  const value = input.value;
  if (reference === "" || value === "") {
    return { ok: false, message: "Enter a reference name and a value." };
  }
  const result = await writeSecret(input.slug, { reference, value });
  if (!result.ok) {
    if (result.kind === "not_found") return { ok: false, message: "Secret input is not available." };
    if (result.kind === "forbidden") return { ok: false, message: "Only a project admin can store a secret." };
    return { ok: false, message: "The secret could not be stored. Try again in a moment." };
  }
  return { ok: true, fingerprint: result.data.fingerprint };
}
