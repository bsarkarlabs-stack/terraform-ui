"use client";

// Local onboarding draft (K01). Save and cancel go through server actions. The API checks the role and the version.
import { useState, type FormEvent } from "react";
import { fieldA11y } from "../lib/field-a11y";
import {
  DRAFT_CONFLICT,
  DRAFT_FORBIDDEN,
  validateOnboardingDraft,
} from "../lib/onboarding";
import { cancelOnboardingDraftAction, saveOnboardingDraftAction } from "../app/onboarding/actions";
import { Alert } from "./ui";

const UNAVAILABLE = "The draft could not be saved. Try again in a moment.";

export type OnboardingDraftView = {
  name: string;
  description: string;
  version: number;
};

export function OnboardingDraftForm({
  slug,
  initial,
  canEdit,
}: {
  slug: string;
  initial: OnboardingDraftView;
  canEdit: boolean;
}) {
  const [name, setName] = useState(initial.name);
  const [description, setDescription] = useState(initial.description);
  const [version, setVersion] = useState(initial.version);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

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

  async function onSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const fields = validateOnboardingDraft({ name, description });
    if (Object.keys(fields).length > 0) {
      setErrors(fields);
      setMessage("Fix the highlighted fields.");
      setNotice(null);
      return;
    }
    setPending(true);
    setMessage(null);
    setNotice(null);
    try {
      const result = await saveOnboardingDraftAction({ slug, name, description, version });
      if (result.ok) {
        setErrors({});
        setVersion(result.draft.version);
        setName(result.draft.name);
        setDescription(result.draft.description);
        setNotice("Draft saved.");
        return;
      }
      setErrors(result.fields);
      setMessage(result.message === DRAFT_CONFLICT ? DRAFT_CONFLICT : result.message);
    } catch {
      setMessage(UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  async function onCancel() {
    if (pending) return;
    setPending(true);
    setMessage(null);
    setNotice(null);
    try {
      const result = await cancelOnboardingDraftAction({ slug });
      if (!result.ok) {
        setMessage(result.message);
        return;
      }
      // Safe cancel: restore the values from page load and drop the saved draft. The project itself is unchanged.
      setName(initial.name);
      setDescription(initial.description);
      setVersion(0);
      setErrors({});
      setNotice("Draft cancelled. The project was not changed.");
    } catch {
      setMessage("The draft could not be cancelled. Try again in a moment.");
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="onboarding-draft-title">
      <h2 id="onboarding-draft-title">Onboarding draft</h2>
      <p className="hint">Save a draft to reopen later. Cancel discards the draft and leaves the project unchanged.</p>
      <form aria-label="Onboarding draft" onSubmit={onSave} noValidate>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="od-name">Draft name</label>
            <input
              id="od-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              {...fieldA11y("od-name", errors.name)}
            />
            {errors.name && (
              <div className="error" id="od-name-error">
                {errors.name}
              </div>
            )}
          </div>
          <div className="field wide">
            <label htmlFor="od-description">Draft description</label>
            <input
              id="od-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              {...fieldA11y("od-description", errors.description)}
            />
            {errors.description && (
              <div className="error" id="od-description-error">
                {errors.description}
              </div>
            )}
          </div>
        </div>
        <p>
          <button className="btn primary" type="submit" disabled={pending}>
            {pending ? "Saving…" : "Save draft"}
          </button>{" "}
          <button className="btn" type="button" onClick={() => void onCancel()} disabled={pending}>
            Cancel draft
          </button>
        </p>
        {message && (
          <p role="alert" className="alert warn">
            {message}
          </p>
        )}
        {notice && <Alert tone="success">{notice}</Alert>}
      </form>
    </section>
  );
}
