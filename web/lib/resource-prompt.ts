// Builds the English prompt that a person pastes into the Cursor agent (or opens with a deep link).
// Pure functions: no network, no storage. Values come from the form, so they are user input, not secrets.
import type { FormField } from "./catalog-api";

export type FieldValues = Record<string, string | boolean>;

export type PromptInput = {
  resourceType: string;
  providerVersion: string;
  fields: FormField[];
  values: FieldValues;
};

export type FieldError = { name: string; message: string };

export type PromptResult = {
  text: string;
  missingRequired: string[];
  errors: FieldError[];
};

export const MAX_TEXT_LENGTH = 256;

// A required text or number field is missing when it is empty. A checkbox is never "missing".
export function missingRequiredFields(fields: FormField[], values: FieldValues): string[] {
  return fields
    .filter((field) => field.required && field.kind !== "bool")
    .filter((field) => {
      const value = values[field.name];
      return typeof value !== "string" || value.trim() === "";
    })
    .map((field) => field.name);
}

// Field-level checks shown next to each input. Empty optional fields are fine.
export function validateValues(fields: FormField[], values: FieldValues): FieldError[] {
  const errors: FieldError[] = [];
  for (const field of fields) {
    if (field.kind === "bool") continue;
    const raw = values[field.name];
    const text = typeof raw === "string" ? raw.trim() : "";
    if (text === "") {
      if (field.required) errors.push({ name: field.name, message: "This field is required." });
      continue;
    }
    if (field.kind === "number") {
      const parsed = Number(text);
      if (!Number.isFinite(parsed)) errors.push({ name: field.name, message: "Enter a number, for example 2." });
      continue;
    }
    if (text.length > MAX_TEXT_LENGTH) {
      errors.push({ name: field.name, message: `Keep it under ${MAX_TEXT_LENGTH} characters.` });
    } else if (/[\u0000-\u001f\u007f]/.test(text)) {
      errors.push({ name: field.name, message: "Use a single line with no control characters." });
    }
  }
  return errors;
}

function renderValue(field: FormField, raw: string | boolean): string {
  if (field.kind === "bool") return raw ? "true" : "false";
  if (field.kind === "number") return String(Number(raw));
  return JSON.stringify(String(raw));
}

export function buildPrompt(input: PromptInput): PromptResult {
  const missing = missingRequiredFields(input.fields, input.values);
  const errors = validateValues(input.fields, input.values);
  const invalid = new Set(errors.map((e) => e.name));

  // Only valid fields with a value go into the prompt. An empty optional field is left to the provider default.
  const lines: string[] = [];
  for (const field of input.fields) {
    const raw = input.values[field.name];
    if (field.kind === "bool") {
      if (raw === true) lines.push(`- ${field.name} = ${renderValue(field, raw)}`);
      continue;
    }
    if (typeof raw === "string" && raw.trim() !== "" && !invalid.has(field.name)) {
      lines.push(`- ${field.name} = ${renderValue(field, raw.trim())}`);
    }
  }

  const valueBlock = lines.length > 0 ? lines.join("\n") : "- (no values given: use only what the rules below allow)";

  const problems: string[] = [];
  if (missing.length > 0) problems.push(`these required fields are empty: ${missing.join(", ")}`);
  if (errors.length > 0) problems.push(`these values are invalid and were left out: ${errors.map((e) => e.name).join(", ")}`);
  const sentences = problems.map((p) => p.charAt(0).toUpperCase() + p.slice(1) + ".");
  const stop =
    problems.length > 0
      ? `Stop before writing any file. ${sentences.join(" ")} Ask me for them.`
      : "All required fields have valid values.";

  const text = [
    `You are the SBE platform Cursor agent. Work only in the current folder.`,
    ``,
    `Task: write Terraform for one resource "${input.resourceType}" (AWS provider ${input.providerVersion}).`,
    ``,
    `Values from the portal form:`,
    valueBlock,
    ``,
    stop,
    ``,
    `Rules:`,
    `1. Create the file "${input.resourceType}.tf" with one resource block. Name the resource "sample".`,
    `2. Put only the values listed above in the block. Do not invent values. Do not add optional arguments that were not given.`,
    `3. Do not put real account IDs, ARNs, keys or passwords in the file. Use variables for anything secret-like.`,
    `4. Run "terraform fmt" in this folder. Do not run terraform init, plan or apply, and do not call AWS or any other cloud API.`,
    `5. Do not run git add, git commit or git push.`,
    `6. Show me the list of changed files and wait for my OK before you submit the diff.`,
    `7. If a tool returns an error, stop and show me the full error text.`,
  ].join("\n");

  return { text, missingRequired: missing, errors };
}
