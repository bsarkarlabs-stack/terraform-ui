"use client";

// The persistent change form (C4-1, C4-2). The primary way to ask for a Terraform change. The values go to the
// server action, which checks them and creates the request. The prompt builder stays on the catalog page only.
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { submitChange } from "@/app/requests/new/actions";
import { referenceExample } from "@/lib/change-reference";
import type { FormField, ResourceForm } from "@/lib/catalog-api";
import type { SelectorOption } from "@/lib/api/inventory";
import { OWNERSHIP_LABELS, labelOf } from "@/lib/inventory-view";
import { selectorKindFor, type ModifyChoice, type SelectorKind } from "@/lib/selector-fields";

type Values = Record<string, string | boolean>;

// Selector values for the fields that have one. null means the values could not be loaded.
export type SelectorValues = Partial<Record<SelectorKind, SelectorOption[] | null>>;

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
}) {
  const router = useRouter();
  const [summary, setSummary] = useState("");
  const [operation, setOperation] = useState<"create" | "modify">(initialOperation);
  const [itemId, setItemId] = useState(initialItemId ?? "");
  const [reference, setReference] = useState("");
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
    const existingItemId = operation === "modify" && itemId !== "" ? itemId : null;
    // A chosen inventory item supplies its own Terraform address; the typed field is disabled then.
    const chosenReference = modifyChoices?.find((choice) => choice.id === itemId)?.reference ?? reference;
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
      attempt.current = { payload, key: crypto.randomUUID() };
    }
    setPending(true);
    setMessage(null);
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

      <fieldset className="field" style={{ border: 0, padding: 0 }}>
        <legend>Operation</legend>
        <label style={{ display: "block" }}>
          <input
            type="radio"
            name="operation"
            value="create"
            checked={operation === "create"}
            onChange={() => setOperation("create")}
          />{" "}
          Create a new resource
        </label>
        <label style={{ display: "block" }}>
          <input
            type="radio"
            name="operation"
            value="modify"
            checked={operation === "modify"}
            onChange={() => setOperation("modify")}
          />{" "}
          Modify an existing resource
        </label>
      </fieldset>

      {operation === "modify" && (
        <>
          <div className="field">
            <label htmlFor="f-item">Existing resource from the inventory</label>
            <select
              id="f-item"
              value={itemId}
              disabled={modifyChoices === null || modifyChoices.length === 0}
              aria-invalid={errors.existing_item_id ? true : undefined}
              aria-describedby={errors.existing_item_id ? "f-item-help f-item-error" : "f-item-help"}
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
          <div className="field">
            <label htmlFor="f-reference">Typed reference (Stage C fallback, unverified)</label>
            <input
              id="f-reference"
              type="text"
              value={reference}
              disabled={itemId !== ""}
              aria-invalid={errors.resource_reference ? true : undefined}
              aria-describedby={errors.resource_reference ? "f-reference-help f-reference-error" : "f-reference-help"}
              onChange={(event) => setReference(event.target.value)}
            />
            <small id="f-reference-help" style={{ display: "block" }}>
              Use this only when no resource is chosen above. For example <code>{referenceExample(form.resource_type)}</code>.{" "}
              <strong>Unverified:</strong> the platform cannot yet check that this resource exists. Until Stage D inventory
              checks it, and Stage G approves the plan, the request is not deployed. The fields below are the desired values
              after the change.
            </small>
            {errors.resource_reference && (
              <span id="f-reference-error" className="error" style={{ display: "block" }}>
                {errors.resource_reference}
              </span>
            )}
          </div>
        </>
      )}

      {form.fields.map((field) => {
        const id = `field-${field.name}`;
        const errorId = `${id}-error`;
        const message = errors[field.name];
        // A field with a selector takes its value from the inventory only (D.10-3). No typed input is shown for it.
        const kind = field.kind === "bool" ? null : selectorKindFor(field.name);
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
                    {option.label} ({labelOf(OWNERSHIP_LABELS, option.ownership_status)})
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
          {pending ? "Sending…" : operation === "modify" ? "Create modify request" : "Create change request"}
        </button>
      </p>
    </form>
  );
}
