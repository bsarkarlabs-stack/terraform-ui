"use client";

// Project create (C2-3) and settings (C2-4) forms. Both call server actions, which call the API. The API decides
// who may do what, and its refusal is shown as a fixed message.
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { createProjectAction, updateProjectAction } from "@/app/projects/actions";
import { Alert } from "@/components/ui";
import { withProject } from "@/lib/onboarding";

const UNAVAILABLE = "The change could not be saved. Try again in a moment.";

function Field({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {hint && !error && <div className="hint">{hint}</div>}
      {error && (
        <div className="error" id={`${id}-error`}>
          {error}
        </div>
      )}
    </div>
  );
}

// continueTo (optional, Stage K wizard): a path such as /onboarding?step=members. After a create, the form goes there
// with ?project=<slug> added. Without it the form opens the new project, as before.
export function ProjectCreateForm({ continueTo }: { continueTo?: string }) {
  const router = useRouter();
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setMessage(null);
    let navigating = false;
    try {
      const result = await createProjectAction({ slug, name, description });
      if (result.ok) {
        // Stays pending until the next page opens, so the form cannot be sent twice.
        navigating = true;
        router.push(continueTo ? withProject(continueTo, slug.trim()) : result.href);
        return;
      }
      setErrors(result.fields);
      setMessage(result.message);
    } catch {
      setMessage(UNAVAILABLE);
    } finally {
      if (!navigating) setPending(false);
    }
  }

  return (
    <form aria-label="Create project form" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <Field id="pc-name" label="Project name" error={errors.name}>
          <input id="pc-name" value={name} onChange={(e) => setName(e.target.value)} aria-invalid={!!errors.name} />
        </Field>
        <Field
          id="pc-slug"
          label="Short name (used in links)"
          error={errors.slug}
          hint="Lowercase letters, digits and dashes. It cannot be changed later."
        >
          <input id="pc-slug" value={slug} onChange={(e) => setSlug(e.target.value)} aria-invalid={!!errors.slug} />
        </Field>
        <div className="field wide">
          <Field id="pc-description" label="Description" error={errors.description}>
            <input
              id="pc-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              aria-invalid={!!errors.description}
            />
          </Field>
        </div>
      </div>
      {message && (
        <p role="alert" className="alert warn">
          {message}
        </p>
      )}
      <p>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Creating…" : "Create project"}
        </button>
      </p>
    </form>
  );
}

export function ProjectSettingsForm({
  slug,
  initial,
}: {
  slug: string;
  initial: { name: string; description: string; policyLabel: string };
}) {
  const [name, setName] = useState(initial.name);
  const [description, setDescription] = useState(initial.description);
  const [policyLabel, setPolicyLabel] = useState(initial.policyLabel);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setMessage(null);
    setSaved(false);
    try {
      const result = await updateProjectAction({ slug, name, description, policyLabel });
      if (result.ok) {
        setSaved(true);
        setErrors({});
        return;
      }
      setErrors(result.fields);
      setMessage(result.message);
    } catch {
      setMessage(UNAVAILABLE);
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label="Project settings form" onSubmit={onSubmit} noValidate>
      <div className="form-grid">
        <Field id="ps-name" label="Project name" error={errors.name}>
          <input id="ps-name" value={name} onChange={(e) => setName(e.target.value)} aria-invalid={!!errors.name} />
        </Field>
        <Field id="ps-policy" label="Policy label" error={errors.policy_label} hint="Names the approval policy set for this project.">
          <input
            id="ps-policy"
            value={policyLabel}
            onChange={(e) => setPolicyLabel(e.target.value)}
            aria-invalid={!!errors.policy_label}
          />
        </Field>
        <div className="field wide">
          <Field id="ps-description" label="Description" error={errors.description}>
            <input
              id="ps-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              aria-invalid={!!errors.description}
            />
          </Field>
        </div>
      </div>
      <div style={{ marginTop: 16, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <button className="btn primary" type="submit" disabled={pending}>
          {pending ? "Saving…" : "Save settings"}
        </button>
      </div>
      {message && (
        <p role="alert" className="alert warn">
          {message}
        </p>
      )}
      {saved && <Alert tone="success">Settings saved.</Alert>}
    </form>
  );
}
