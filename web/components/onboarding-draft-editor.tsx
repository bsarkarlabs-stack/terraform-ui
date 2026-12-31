"use client";

// Onboarding draft editor (K05): edit, stale save, lost connection, removed permission, reconnect, undo and cancel.
// The state rules are in lib/onboarding-draft-state.ts. Save, reload and cancel go through server actions, and the
// API checks the role and the version on every call.
import { useEffect, useReducer, useRef, useState, type FormEvent } from "react";
import { fieldA11y } from "../lib/field-a11y";
import { DRAFT_CONFLICT, DRAFT_FORBIDDEN, validateOnboardingDraft } from "../lib/onboarding";
import {
  createDraftState,
  draftReducer,
  isDraftDirty,
  needsCancelConfirmation,
  saveFailureEvent,
  type DraftEvent,
  type DraftFields,
  type DraftSnapshot,
  type DraftState,
} from "../lib/onboarding-draft-state";
import { cancelOnboardingDraftAction, reloadOnboardingDraftAction, saveOnboardingDraftAction } from "../app/onboarding/actions";
import { Alert } from "./ui";

const CANCEL_UNAVAILABLE = "The draft could not be cancelled. Try again in a moment.";

// Reloads the saved draft. A failed reload while offline keeps the unsaved input (the reducer does not touch fields).
async function reloadDraft(slug: string, dispatch: (event: DraftEvent) => void): Promise<void> {
  try {
    const result = await reloadOnboardingDraftAction({ slug });
    if (result.ok) dispatch({ type: "reloaded", draft: result.draft });
    else if (result.access === "forbidden") dispatch({ type: "revoked", message: result.message });
    else dispatch({ type: "lost" });
  } catch {
    dispatch({ type: "lost" });
  }
}

export function OnboardingDraftEditor({
  slug,
  initial,
  canEdit,
}: {
  slug: string;
  initial: DraftSnapshot;
  canEdit: boolean;
}) {
  const [state, dispatch] = useReducer(draftReducer, initial, createDraftState);
  const [pending, setPending] = useState(false);
  // Synchronous guard: two Enter presses before the next render must send one save, not two.
  const busy = useRef(false);

  // Reconnect: when the browser reports it is back online, reload the saved draft.
  useEffect(() => {
    if (!canEdit) return;
    const onOnline = () => void reloadDraft(slug, dispatch);
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [slug, canEdit]);

  if (!canEdit) {
    return (
      <section aria-labelledby="onboarding-draft-title">
        <h2 id="onboarding-draft-title">Onboarding draft</h2>
        <Alert tone="info">{DRAFT_FORBIDDEN}</Alert>
        <p>
          Name: {initial.name || "—"}
          <br />
          Description: {initial.description || "—"}
        </p>
      </section>
    );
  }

  async function save(fields: DraftFields) {
    if (busy.current) return;
    const errors = validateOnboardingDraft(fields);
    if (Object.keys(errors).length > 0) {
      dispatch({ type: "refused", message: "Fix the highlighted fields.", fields: errors });
      return;
    }
    busy.current = true;
    setPending(true);
    try {
      const result = await saveOnboardingDraftAction({
        slug,
        name: fields.name,
        description: fields.description,
        version: state.saved.version,
      });
      if (result.ok) {
        dispatch({ type: "saved", draft: result.draft, submitted: fields });
        return;
      }
      dispatch(saveFailureEvent(result.message, result.fields));
      // A stale save: load the newer saved draft next to the unsaved input. Nothing is overwritten without a choice.
      if (result.message === DRAFT_CONFLICT) await reloadDraft(slug, dispatch);
    } catch {
      dispatch({ type: "lost" });
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  async function cancel() {
    if (busy.current) return;
    // With unsaved input, the first click only asks again. The input is kept until the second click.
    if (needsCancelConfirmation(state)) {
      dispatch({ type: "cancel-request" });
      return;
    }
    busy.current = true;
    setPending(true);
    try {
      const result = await cancelOnboardingDraftAction({ slug });
      if (result.ok) dispatch({ type: "cancelled", project: { name: initial.name, description: initial.description } });
      else dispatch(saveFailureEvent(result.message, result.fields));
    } catch {
      dispatch({ type: "refused", message: CANCEL_UNAVAILABLE, fields: {} });
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  return (
    <OnboardingDraftView
      state={state}
      pending={pending}
      handlers={{
        onEdit: (field, value) => dispatch({ type: "edit", field, value }),
        onSubmit: (event: FormEvent<HTMLFormElement>) => {
          event.preventDefault();
          void save(state.fields);
        },
        onUndo: () => dispatch({ type: "undo" }),
        onRetry: () => void save(state.fields),
        onReconnect: () => void reloadDraft(slug, dispatch),
        onUseNewer: () => dispatch({ type: "use-newer" }),
        onCancel: () => void cancel(),
      }}
    />
  );
}

export type DraftViewHandlers = {
  onEdit: (field: keyof DraftFields, value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onUndo: () => void;
  onRetry: () => void;
  onReconnect: () => void;
  onUseNewer: () => void;
  onCancel: () => void;
};

// Presentational. Renders every state from the reducer's state alone, so each state can be tested without a browser.
// Revoked: the typed values stay visible but read-only, and no save, undo or cancel control is shown.
export function OnboardingDraftView({
  state,
  pending,
  handlers,
}: {
  state: DraftState;
  pending: boolean;
  handlers: DraftViewHandlers;
}) {
  const revoked = state.access === "revoked";
  const dirty = isDraftDirty(state);
  const cancelLabel = state.confirmCancel ? "Confirm cancel draft" : "Cancel draft";
  return (
    <section aria-labelledby="onboarding-draft-title">
      <h2 id="onboarding-draft-title">Onboarding draft</h2>
      {revoked ? (
        <Alert tone="error">{state.message}</Alert>
      ) : (
        <p className="hint">
          Save a draft to reopen later. Undo drops unsaved input and returns to the saved draft. Cancel discards the saved
          draft and leaves the project unchanged.
        </p>
      )}
      <form
        aria-label="Onboarding draft"
        aria-busy={pending}
        onSubmit={revoked ? (event) => event.preventDefault() : handlers.onSubmit}
        noValidate
      >
        <div className="form-grid">
          <div className="field">
            <label htmlFor="od-name">Draft name</label>
            <input
              id="od-name"
              value={state.fields.name}
              readOnly={revoked || pending}
              onChange={(e) => handlers.onEdit("name", e.target.value)}
              {...fieldA11y("od-name", state.errors.name)}
            />
            {state.errors.name && (
              <div className="error" id="od-name-error">
                {state.errors.name}
              </div>
            )}
          </div>
          <div className="field wide">
            <label htmlFor="od-description">Draft description</label>
            <input
              id="od-description"
              value={state.fields.description}
              readOnly={revoked || pending}
              onChange={(e) => handlers.onEdit("description", e.target.value)}
              {...fieldA11y("od-description", state.errors.description)}
            />
            {state.errors.description && (
              <div className="error" id="od-description-error">
                {state.errors.description}
              </div>
            )}
          </div>
        </div>
        {!revoked && (
          <>
            <p>
              {/* Save, retry and cancel use aria-disabled, not disabled, so a focused button keeps focus while a save runs.
                  The busy ref in the editor blocks the second submit, so the click is still ignored. */}
              <button className="btn primary" type="submit" aria-disabled={pending}>
                {pending ? "Saving…" : "Save draft"}
              </button>{" "}
              {state.connection === "lost" && (
                <button className="btn" type="button" onClick={handlers.onRetry} aria-disabled={pending}>
                  Retry save
                </button>
              )}{" "}
              <button className="btn" type="button" onClick={handlers.onUndo} disabled={pending || !dirty}>
                Undo unsaved changes
              </button>{" "}
              <button className="btn" type="button" onClick={handlers.onCancel} aria-disabled={pending}>
                {cancelLabel}
              </button>
            </p>
            {state.connection === "lost" && (
              <p>
                <button className="btn" type="button" onClick={handlers.onReconnect} disabled={pending}>
                  Reconnect and reload draft
                </button>
              </p>
            )}
            {state.message && (
              <p role="alert" className="alert warn">
                {state.message}
              </p>
            )}
            {state.notice && <Alert tone="success">{state.notice}</Alert>}
          </>
        )}
      </form>
      {!revoked && state.newer && (
        <section aria-labelledby="od-newer-title" className="panel">
          <h3 id="od-newer-title">Newer saved draft (version {state.newer.version})</h3>
          <p>
            Name: {state.newer.name || "—"}
            <br />
            Description: {state.newer.description || "—"}
          </p>
          <button className="btn" type="button" onClick={handlers.onUseNewer} disabled={pending}>
            Load newer draft
          </button>
        </section>
      )}
    </section>
  );
}
