"use client";

import { useMemo, useState } from "react";
import type { FormField, ResourceForm } from "@/lib/catalog-api";
import { buildPrompt, type FieldValues } from "@/lib/resource-prompt";

function initialValues(fields: FormField[]): FieldValues {
  const values: FieldValues = {};
  for (const field of fields) values[field.name] = field.kind === "bool" ? false : "";
  return values;
}

export function ResourceRequestForm({ form }: { form: ResourceForm }) {
  const [values, setValues] = useState<FieldValues>(() => initialValues(form.fields));
  const [copied, setCopied] = useState(false);

  const prompt = useMemo(
    () =>
      buildPrompt({
        resourceType: form.resource_type,
        providerVersion: form.provider_version,
        fields: form.fields,
        values,
      }),
    [form, values],
  );

  const cursorLink = `cursor://anysphere.cursor-deeplink/prompt?text=${encodeURIComponent(prompt.text)}`;

  function setValue(name: string, value: string | boolean) {
    setValues((current) => ({ ...current, [name]: value }));
    setCopied(false);
  }

  async function copyPrompt() {
    try {
      await navigator.clipboard.writeText(prompt.text);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <>
      <form aria-label={`${form.resource_type} form`} onSubmit={(event) => event.preventDefault()}>
        {form.fields.map((field) => (
          <p key={field.name}>
            <label>
              {field.name}
              {field.required ? " (required)" : ""}
              <br />
              {field.kind === "bool" ? (
                <input
                  type="checkbox"
                  name={field.name}
                  checked={values[field.name] === true}
                  onChange={(event) => setValue(field.name, event.target.checked)}
                />
              ) : (
                <input
                  type={field.kind === "number" ? "number" : "text"}
                  name={field.name}
                  required={field.required}
                  value={String(values[field.name] ?? "")}
                  onChange={(event) => setValue(field.name, event.target.value)}
                />
              )}
            </label>
            <br />
            <small>{field.description || "No description in the provider schema."}</small>
          </p>
        ))}
        <button type="button" disabled>
          Create request (waits for the database step, D3)
        </button>
      </form>

      <section aria-labelledby="prompt-heading">
        <h2 id="prompt-heading">Prompt for the Cursor agent</h2>
        {prompt.missingRequired.length > 0 && (
          <p role="status">Required fields still empty: {prompt.missingRequired.join(", ")}.</p>
        )}
        <textarea readOnly rows={18} cols={80} value={prompt.text} aria-label="Generated prompt" />
        <p>
          <button type="button" onClick={copyPrompt}>
            {copied ? "Copied" : "Copy prompt"}
          </button>{" "}
          <a href={cursorLink}>Open in Cursor</a>{" "}
          <small>(Opening in Cursor fills the prompt. Whether it also runs by itself is not verified yet.)</small>
        </p>
      </section>
    </>
  );
}
