"use client";

import Link from "next/link";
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
  // A field shows its error only after the person has left it once (or tried to copy the prompt).
  const [touched, setTouched] = useState<Set<string>>(() => new Set());
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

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

  const errorFor = (name: string) => prompt.errors.find((e) => e.name === name)?.message;
  const cursorLink = `cursor://anysphere.cursor-deeplink/prompt?text=${encodeURIComponent(prompt.text)}`;

  function setValue(name: string, value: string | boolean) {
    setValues((current) => ({ ...current, [name]: value }));
    setCopied(false);
  }

  function touch(name: string) {
    setTouched((current) => new Set(current).add(name));
  }

  async function copyPrompt() {
    // Show every problem before copying, so a broken prompt is never copied silently.
    setTouched(new Set(form.fields.map((f) => f.name)));
    if (prompt.errors.length > 0 || prompt.missingRequired.length > 0) {
      setCopied(false);
      setCopyFailed(false);
      return;
    }
    try {
      await navigator.clipboard.writeText(prompt.text);
      setCopied(true);
      setCopyFailed(false);
    } catch {
      setCopied(false);
      setCopyFailed(true);
    }
  }

  const blocked = prompt.errors.length > 0 || prompt.missingRequired.length > 0;

  return (
    <>
      <form aria-label={`${form.resource_type} form`} onSubmit={(event) => event.preventDefault()} noValidate>
        {form.fields.map((field) => {
          const id = `field-${field.name}`;
          const message = touched.has(field.name) ? errorFor(field.name) : undefined;
          const errorId = `${id}-error`;
          const described = field.description || "No description in the provider schema.";
          return (
            <p key={field.name}>
              <label htmlFor={id}>
                {field.name}
                {field.required ? " (required)" : ""}
              </label>
              <br />
              {field.kind === "bool" ? (
                <input
                  id={id}
                  type="checkbox"
                  name={field.name}
                  checked={values[field.name] === true}
                  aria-describedby={`${id}-help`}
                  onChange={(event) => setValue(field.name, event.target.checked)}
                />
              ) : (
                <input
                  id={id}
                  type="text"
                  inputMode={field.kind === "number" ? "decimal" : undefined}
                  name={field.name}
                  required={field.required}
                  value={String(values[field.name] ?? "")}
                  aria-invalid={message ? true : undefined}
                  aria-describedby={message ? `${id}-help ${errorId}` : `${id}-help`}
                  onChange={(event) => setValue(field.name, event.target.value)}
                  onBlur={() => touch(field.name)}
                />
              )}
              <br />
              <small id={`${id}-help`}>{described}</small>
              {message && (
                <span id={errorId} className="error" style={{ display: "block" }}>
                  {message}
                </span>
              )}
            </p>
          );
        })}
        <button type="button" disabled>
          Create request (waits for the database step, D3)
        </button>
      </form>

      <section aria-labelledby="prompt-heading">
        <h2 id="prompt-heading">Prompt for the Cursor agent (temporary)</h2>
        <p className="hint">
          Temporary. This prompt is copied and pasted by hand. The main way to ask for a change is{" "}
          <Link href="/requests/new">New change</Link>, which saves the request and shows its status here.
        </p>
        {blocked && (
          <p role="status" className="alert warn">
            {prompt.missingRequired.length > 0 && <>Required fields still empty: {prompt.missingRequired.join(", ")}. </>}
            {prompt.errors.length > 0 && <>Fix these values: {prompt.errors.map((e) => e.name).join(", ")}.</>}
          </p>
        )}
        <textarea readOnly rows={18} cols={80} value={prompt.text} aria-label="Generated prompt" />
        <p>
          <button type="button" className="btn primary" onClick={copyPrompt} aria-describedby="copy-status">
            {copied ? "Copied" : "Copy prompt"}
          </button>{" "}
          <a href={cursorLink}>Open in Cursor</a>{" "}
          <small>(Opening in Cursor fills the prompt. Whether it also runs by itself is not verified yet.)</small>
        </p>
        <p id="copy-status" role="status" className="hint">
          {copied && "Prompt copied to the clipboard."}
          {copyFailed && "Copy failed. Select the text above and copy it by hand."}
          {!copied && !copyFailed && blocked && "Fix the fields above before copying."}
        </p>
      </section>
    </>
  );
}
