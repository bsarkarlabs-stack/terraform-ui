"use client";

// The persistent change form (C4-1, C4-2). The primary way to ask for a Terraform change. The values go to the
// server action, which checks them and creates the request. The prompt builder stays on the catalog page only.
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { submitChange } from "@/app/requests/new/actions";
import type { FormField, ResourceForm } from "@/lib/catalog-api";

type Values = Record<string, string | boolean>;

function initialValues(fields: FormField[]): Values {
  const values: Values = {};
  for (const field of fields) values[field.name] = field.kind === "bool" ? false : "";
  return values;
}

export function NewChangeForm({
  slug,
  targetKey,
  targetLabel,
  form,
}: {
  slug: string;
  targetKey: string;
  targetLabel: string;
  form: ResourceForm;
}) {
  const router = useRouter();
  const [summary, setSummary] = useState("");
  const [values, setValues] = useState<Values>(() => initialValues(form.fields));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // One key per distinct submission. A retry with the same values reuses the key, so a double click cannot make
  // two requests. Changed values get a new key (the API refuses a reused key with different input).
  const attempt = useRef<{ payload: string; key: string } | null>(null);

  function setValue(name: string, value: string | boolean) {
    setValues((current) => ({ ...current, [name]: value }));
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const payload = JSON.stringify({ slug, targetKey, resourceType: form.resource_type, summary, values });
    if (!attempt.current || attempt.current.payload !== payload) {
      attempt.current = { payload, key: crypto.randomUUID() };
    }
    setPending(true);
    setMessage(null);
    const result = await submitChange({
      slug,
      targetKey,
      resourceType: form.resource_type,
      summary,
      values,
      idempotencyKey: attempt.current.key,
    });
    if (result.ok) {
      router.push(result.href);
      return;
    }
    setPending(false);
    setErrors(result.fields);
    setMessage(result.message);
  }

  return (
    <form aria-label={`New ${form.resource_type} change`} onSubmit={onSubmit} noValidate>
      <p className="hint">
        Target: <strong>{targetLabel}</strong>. Resource type: <code>{form.resource_type}</code>.
      </p>

      <div className="field">
        <label htmlFor="f-summary">Summary (required)</label>
        <input
          id="f-summary"
          type="text"
          value={summary}
          maxLength={200}
          aria-invalid={errors.summary ? true : undefined}
          aria-describedby={errors.summary ? "f-summary-error" : undefined}
          onChange={(event) => setSummary(event.target.value)}
        />
        {errors.summary && (
          <span id="f-summary-error" className="error" style={{ display: "block" }}>
            {errors.summary}
          </span>
        )}
      </div>

      {form.fields.map((field) => {
        const id = `field-${field.name}`;
        const errorId = `${id}-error`;
        const message = errors[field.name];
        return (
          <div className="field" key={field.name}>
            <label htmlFor={id}>
              {field.name}
              {field.required ? " (required)" : ""}
            </label>
            {field.kind === "bool" ? (
              <input
                id={id}
                type="checkbox"
                checked={values[field.name] === true}
                aria-describedby={`${id}-help`}
                onChange={(event) => setValue(field.name, event.target.checked)}
              />
            ) : (
              <input
                id={id}
                type="text"
                inputMode={field.kind === "number" ? "decimal" : undefined}
                value={String(values[field.name] ?? "")}
                aria-invalid={message ? true : undefined}
                aria-describedby={message ? `${id}-help ${errorId}` : `${id}-help`}
                onChange={(event) => setValue(field.name, event.target.value)}
              />
            )}
            <small id={`${id}-help`} style={{ display: "block" }}>
              {field.description || "No description in the provider schema."}
            </small>
            {message && (
              <span id={errorId} className="error" style={{ display: "block" }}>
                {message}
              </span>
            )}
          </div>
        );
      })}

      {message && (
        <p role="alert" className="alert warn">
          {message}
        </p>
      )}

      <p>
        <button type="submit" className="btn primary" disabled={pending} aria-busy={pending || undefined}>
          {pending ? "Sending…" : "Create change request"}
        </button>
      </p>
    </form>
  );
}
