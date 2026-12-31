"use client";

// The persistent change form (C4-1, C4-2). The primary way to ask for a Terraform change. The values go to the
// server action, which checks them and creates the request. The prompt builder stays on the catalog page only.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { OperationChoice } from "@/components/OperationChoice";
import { ReviewSummary } from "@/components/ReviewSummary";
import { submitChange } from "@/app/requests/new/actions";
import type { FormField, ResourceForm } from "@/lib/catalog-api";
import type { SelectorOption } from "@/lib/api/inventory";
import { changeFields } from "@/lib/change-payload";
import { reviewProblems, reviewRows } from "../lib/change-review";
import { OWNERSHIP_LABELS, labelOf } from "@/lib/inventory-view";
import { selectorKindFor, type ModifyChoice, type SelectorKind } from "@/lib/selector-fields";
import { newIdempotencyKey } from "@/components/idempotency-key";

type Values = Record<string, string | boolean>;

// Selector values for the fields that have one. null means the values could not be loaded. The target's VPC list
// (GET /targets/{key}/vpcs) carries no ownership, so none is shown for it.
type Choice = Omit<SelectorOption, "ownership_status"> & { ownership_status?: string };
export type SelectorValues = Partial<Record<SelectorKind, Choice[] | null>>;

function initialValues(fields: FormField[]): Values {
  const values: Values = {};
  for (const field of fields) values[field.name] = field.kind === "bool" ? false : "";
  return values;
}

// The chosen modify item is sent only for a modify request (D.10-3). Its value is "" when nothing is chosen.
export function NewChangeForm({
  slug,
  targetKey,
  targetLabel,
  form,
  selectors,
  modifyChoices,
  initialOperation,
  initialItemId,
  dedicatedHref,
}: {
  slug: string;
  targetKey: string;
  targetLabel: string;
  form: ResourceForm;
  selectors: SelectorValues;
  // The inventory items a modify request may start from, computed on the server. null means they could not be loaded.
  modifyChoices: ModifyChoice[] | null;
  initialOperation: "create" | "modify";
  // Set when the form was opened from an inventory row. The page checks it is one of modifyChoices.
  initialItemId: string | null;
  // Subnets and security groups are created on their own forms, which know the VPC and apply the platform rules. The
  // provider fields here cannot express them, so a create is not sent from this form.
  dedicatedHref?: string;
}) {
  const router = useRouter();
  const [summary, setSummary] = useState("");
  const [operation, setOperation] = useState<"create" | "modify">(initialOperation);
  const [itemId, setItemId] = useState(initialItemId ?? "");
  const [values, setValues] = useState<Values>(() => initialValues(form.fields));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // The review belongs to one exact set of values: the key of the values it was opened for. An edit closes it.
  const [reviewing, setReviewing] = useState<string | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const reviewButton = useRef<HTMLButtonElement>(null);
  // One key per distinct submission. A retry with the same values reuses the key, so a double click cannot make
  // two requests. Changed values get a new key (the API refuses a reused key with different input).
  const attempt = useRef<{ payload: string; key: string } | null>(null);

  const chosen = modifyChoices?.find((choice) => choice.id === itemId) ?? null;
  const valuesKey = JSON.stringify([operation, itemId, summary, values]);
  const reviewInput = {
    targetLabel,
    resourceType: form.resource_type,
    operation,
    summary,
    fields: changeFields(form.resource_type, operation, form.fields),
    values,
    existingItemId: operation === "modify" && itemId !== "" ? itemId : null,
    modifyLabel: chosen?.label ?? null,
  };

  // A refused value keeps the form on screen and moves focus to the first field that failed (keyboard users, F7).
  useEffect(() => {
    if (Object.keys(errors).length === 0) return;
    formRef.current?.querySelector<HTMLElement>("[aria-invalid='true']")?.focus();
  }, [errors]);

  function setValue(name: string, value: string | boolean) {
    setValues((current) => ({ ...current, [name]: value }));
  }

  // Checks the values the same way the server does, then shows the typed review. Nothing is sent from here.
  function onReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const found = reviewProblems(reviewInput);
    setMessage(null);
    setErrors(found);
    setReviewing(Object.keys(found).length === 0 ? valuesKey : null);
  }

  // Creates the request from the reviewed values. The server checks them again and marks any refused field.
  async function send() {
    if (pending) return;
    const existingItemId = operation === "modify" && itemId !== "" ? itemId : null;
    // A chosen inventory item supplies its own Terraform address.
    // A modify takes its Terraform address from the chosen inventory item only. Without one, the API refuses it.
    const chosenReference = modifyChoices?.find((choice) => choice.id === itemId)?.reference ?? "";
    const payload = JSON.stringify({
      slug,
      targetKey,
      resourceType: form.resource_type,
      operation,
      existingItemId,
      reference: operation === "modify" ? chosenReference : "",
      summary,
      values,
    });
    if (!attempt.current || attempt.current.payload !== payload) {
      attempt.current = { payload, key: newIdempotencyKey() };
    }
    setPending(true);
    setMessage(null);
    let navigating = false;
    try {
      const result = await submitChange({
        slug,
        targetKey,
        resourceType: form.resource_type,
        operation,
        resourceReference: chosenReference,
        existingItemId,
        summary,
        values,
        idempotencyKey: attempt.current.key,
      });
      if (result.ok) {
        // Stays pending until the next page opens, so a second click cannot send the form again.
        navigating = true;
        router.push(result.href);
        return;
      }
      // A refused request goes back to the form, with the refused fields marked.
      setReviewing(null);
      setErrors(result.fields);
      setMessage(result.message);
    } catch {
      setReviewing(null);
      setMessage("The change request could not be sent. Try again in a moment.");
    } finally {
      if (!navigating) setPending(false);
    }
  }

  if (dedicatedHref && operation === "create") {
    return (
      <>
        <OperationChoice operation={operation} onChange={setOperation} />
        <p className="notice">
          A new <code>{form.resource_type}</code> is requested on its own form, which lists the VPCs of {targetLabel}.
        </p>
        <p>
          <Link className="btn primary" href={dedicatedHref}>
            Open the {form.resource_type} form
          </Link>
        </p>
      </>
    );
  }

  return (
    <>
      <form ref={formRef} aria-label={`New ${form.resource_type} change`} onSubmit={onReview} noValidate>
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

        <OperationChoice operation={operation} onChange={setOperation} />

        {operation === "modify" && (
          <>
            <div className="field">
              <label htmlFor="f-item">Existing resource from the inventory</label>
              <select
                id="f-item"
                value={itemId}
                disabled={modifyChoices === null || modifyChoices.length === 0}
                aria-invalid={errors.existing_item_id || errors.resource_reference ? true : undefined}
                aria-describedby={["f-item-help", errors.existing_item_id ? "f-item-error" : null, errors.resource_reference ? "f-item-reference-error" : null].filter(Boolean).join(" ")}
                onChange={(event) => setItemId(event.target.value)}
              >
                <option value="">
                  {modifyChoices === null
                    ? "The inventory could not be loaded"
                    : modifyChoices.length > 0
                      ? "Choose a resource"
                      : "No Terraform-managed resource of this type in the inventory yet"}
                </option>
                {(modifyChoices ?? []).map((choice) => (
                  <option key={choice.id} value={choice.id}>
                    {choice.label} ({choice.deployed ? "deployed: direct change" : "configuration-only change"})
                  </option>
                ))}
              </select>
              <small id="f-item-help" style={{ display: "block" }}>
                Only resources that Terraform manages are listed. A deployed resource takes a direct change. A resource that
                takes a configuration-only change when its Terraform source is verified, whatever its deployment status. Unmanaged resources cannot be chosen here; they use the Import workflow.
              </small>
              {errors.existing_item_id && (
                <span id="f-item-error" className="error" style={{ display: "block" }}>
                  {errors.existing_item_id}
                </span>
              )}
            </div>
            {errors.resource_reference && (
              <span id="f-item-reference-error" className="error" style={{ display: "block" }}>
                {errors.resource_reference}
              </span>
            )}
          </>
        )}

        {changeFields(form.resource_type, operation, form.fields).map((field) => {
          const id = `field-${field.name}`;
          const errorId = `${id}-error`;
          const message = errors[field.name];
          // A field with a selector takes its value from the inventory only (D.10-3). No typed input is shown for it.
          const kind = field.kind === "bool" ? null : (field.selector ?? selectorKindFor(field.name));
          const choices = kind ? (selectors[kind] ?? null) : null;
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
              ) : field.options ? (
                <select
                  id={id}
                  value={String(values[field.name] ?? "")}
                  aria-invalid={message ? true : undefined}
                  aria-describedby={message ? `${id}-help ${errorId}` : `${id}-help`}
                  onChange={(event) => setValue(field.name, event.target.value)}
                >
                  <option value="">Choose a value</option>
                  {field.options.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              ) : kind ? (
                <select
                  id={id}
                  value={String(values[field.name] ?? "")}
                  disabled={choices === null || choices.length === 0}
                  aria-invalid={message ? true : undefined}
                  aria-describedby={message ? `${id}-help ${errorId}` : `${id}-help`}
                  onChange={(event) => setValue(field.name, event.target.value)}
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
                      {option.ownership_status ? ` (${labelOf(OWNERSHIP_LABELS, option.ownership_status)})` : ""}
                    </option>
                  ))}
                </select>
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
                {kind ? " Choose from this target's inventory. Only deployed resources are offered." : ""}
              </small>
              {kind && choices !== null && choices.length === 0 && (
                <small style={{ display: "block" }}>
                  <Link href={`/inventory?project=${encodeURIComponent(slug)}&target=${encodeURIComponent(targetKey)}`}>
                    Open the inventory of this target
                  </Link>{" "}
                  to run a discovery, then reload this page.
                </small>
              )}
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
          <button
            ref={reviewButton}
            type="submit"
            className="btn primary"
            disabled={pending}
            aria-busy={pending || undefined}
          >
            {pending ? "Sending…" : operation === "modify" ? "Review modify request" : "Review request"}
          </button>
        </p>
      </form>
      {reviewing === valuesKey && (
        <ReviewSummary
          rows={reviewRows(reviewInput)}
          pending={pending}
          onSubmit={() => void send()}
          onBack={() => {
            setReviewing(null);
            reviewButton.current?.focus();
          }}
        />
      )}
    </>
  );
}
