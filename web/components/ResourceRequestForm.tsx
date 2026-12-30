"use client";

import Link from "next/link";
import { useMemo, useRef, useState, type FormEvent } from "react";
import { submitChange } from "@/app/requests/new/actions";
import { ReviewSummary } from "@/components/ReviewSummary";
import { useReviewedSubmit } from "@/components/use-reviewed-submit";
import type { SelectorOption } from "@/lib/api/inventory";
import { summaryError } from "@/lib/network-submit";
import { selectorKindFor, type SelectorKind } from "@/lib/selector-fields";
import type { FormField, ResourceForm } from "@/lib/catalog-api";
import { buildPrompt, type FieldValues } from "@/lib/resource-prompt";

function initialValues(fields: FormField[]): FieldValues {
  const values: FieldValues = {};
  for (const field of fields) values[field.name] = field.kind === "bool" ? false : "";
  return values;
}

// Where the request goes. Without it (no project or target) the form can only build the prompt.
export type RequestContext = {
  slug: string;
  targetKey: string;
  targetLabel: string;
  // Inventory values for the fields that have a selector; null when they could not be loaded.
  selectors: Partial<Record<SelectorKind, SelectorOption[] | null>>;
};

export function ResourceRequestForm({ form, context }: { form: ResourceForm; context?: RequestContext }) {
  const [values, setValues] = useState<FieldValues>(() => initialValues(form.fields));
  // A field shows its error only after the person has left it once (or tried to copy the prompt).
  const [touched, setTouched] = useState<Set<string>>(() => new Set());
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  const [summary, setSummary] = useState("");
  const [tried, setTried] = useState(false);
  const request = useReviewedSubmit(JSON.stringify([values, summary]));
  const reviewButton = useRef<HTMLButtonElement>(null);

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

  const errorFor = (name: string) =>
    prompt.errors.find((e) => e.name === name)?.message ??
    (tried && prompt.missingRequired.includes(name) ? "This field is required." : request.fields[name]);
  const summaryProblem = tried ? (summaryError(summary) ?? request.fields.summary) : request.fields.summary;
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

  function onReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setTried(true);
    setTouched(new Set(form.fields.map((f) => f.name)));
    if (context && !blocked && !summaryError(summary)) request.review();
  }

  return (
    <>
      <form aria-label={`${form.resource_type} form`} onSubmit={onReview} noValidate>
        {form.fields.map((field) => {
          const id = `field-${field.name}`;
          const message = touched.has(field.name) ? errorFor(field.name) : undefined;
          const errorId = `${id}-error`;
          const described = field.description || "No description in the provider schema.";
          const kind = context && field.kind !== "bool" ? selectorKindFor(field.name) : null;
          const choices = kind ? (context?.selectors[kind] ?? null) : null;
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
              ) : kind ? (
                <select
                  id={id}
                  name={field.name}
                  value={String(values[field.name] ?? "")}
                  aria-invalid={message ? true : undefined}
                  aria-describedby={message ? `${id}-help ${errorId}` : `${id}-help`}
                  onChange={(event) => setValue(field.name, event.target.value)}
                  onBlur={() => touch(field.name)}
                >
                  <option value="">
                    {choices === null
                      ? "The inventory values could not be loaded"
                      : choices.length > 0
                        ? "Choose a value"
                        : "No values in the inventory for this target yet"}
                  </option>
                  {(choices ?? []).map((option) => (
                    <option key={option.id} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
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
        {context ? (
          <>
            <p>
              <label htmlFor="field-summary">Summary (required)</label>
              <br />
              <input
                id="field-summary"
                type="text"
                maxLength={200}
                value={summary}
                aria-invalid={summaryProblem ? true : undefined}
                aria-describedby={summaryProblem ? "field-summary-error" : undefined}
                onChange={(event) => setSummary(event.target.value)}
              />
              {summaryProblem && (
                <span id="field-summary-error" className="error" style={{ display: "block" }}>
                  {summaryProblem}
                </span>
              )}
            </p>
            <button type="submit" className="btn primary" ref={reviewButton}>
              Review request
            </button>
          </>
        ) : (
          <p className="hint">Choose a project with a target to create a request.</p>
        )}
      </form>

      {request.message && (
        <p role="alert" className="alert warn">
          {request.message}
        </p>
      )}
      {context && request.reviewing && (
        <ReviewSummary
          rows={[
            { label: "Target", value: context.targetLabel },
            { label: "Resource type", value: form.resource_type },
            ...form.fields.map((f) => ({ label: f.name, value: String(values[f.name] ?? "") || "(not set)" })),
            { label: "Summary", value: summary.trim() },
          ]}
          pending={request.pending}
          onBack={() => {
            request.close();
            reviewButton.current?.focus();
          }}
          onSubmit={() =>
            request.submit((idempotencyKey) =>
              submitChange({
                slug: context.slug,
                targetKey: context.targetKey,
                resourceType: form.resource_type,
                operation: "create",
                resourceReference: "",
                existingItemId: null,
                summary,
                values,
                idempotencyKey,
              }),
            )
          }
        />
      )}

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
