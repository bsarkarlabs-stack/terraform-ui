"use client";

// Client lifecycle forms (J02): provision a second client, and archive a client project after the slug is typed again.
// The server actions check the flag and the platform administrator role; the forms only show what they answer.
import { useState, type FormEvent } from "react";
import { offboardProjectAction, provisionClientAction } from "@/app/clients/actions";

export function ClientProvisionForm() {
  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [adminLogin, setAdminLogin] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setMessage(null);
    try {
      const result = await provisionClientAction({ slug, name, adminLogin });
      if (result.ok) {
        setMessage({ ok: true, text: result.message });
        setSlug("");
        setName("");
        setAdminLogin("");
        setErrors({});
      } else {
        setMessage({ ok: false, text: result.message });
        setErrors(result.fields);
      }
    } catch {
      setMessage({ ok: false, text: "The client could not be provisioned. Try again in a moment." });
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label="Provision a client" onSubmit={onSubmit} noValidate>
      <p>
        <label htmlFor="client-slug">Project slug</label>{" "}
        <input
          id="client-slug"
          name="slug"
          type="text"
          value={slug}
          onChange={(e) => setSlug(e.target.value)}
          aria-invalid={errors.slug ? true : undefined}
          aria-describedby={errors.slug ? "client-slug-error" : undefined}
        />
        {errors.slug && (
          <span id="client-slug-error" className="hint" role="alert">
            {errors.slug}
          </span>
        )}
      </p>
      <p>
        <label htmlFor="client-name">Client name</label>{" "}
        <input
          id="client-name"
          name="name"
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          aria-invalid={errors.name ? true : undefined}
          aria-describedby={errors.name ? "client-name-error" : undefined}
        />
        {errors.name && (
          <span id="client-name-error" className="hint" role="alert">
            {errors.name}
          </span>
        )}
      </p>
      <p>
        <label htmlFor="client-admin-login">Admin login</label>{" "}
        <input
          id="client-admin-login"
          name="adminLogin"
          type="text"
          value={adminLogin}
          onChange={(e) => setAdminLogin(e.target.value)}
          aria-invalid={errors.adminLogin ? true : undefined}
          aria-describedby={errors.adminLogin ? "client-admin-login-error" : undefined}
        />
        {errors.adminLogin && (
          <span id="client-admin-login-error" className="hint" role="alert">
            {errors.adminLogin}
          </span>
        )}
      </p>
      <button className="btn primary" type="submit" aria-disabled={pending}>
        {pending ? "Provisioning..." : "Provision client"}
      </button>
      <p role="status" className="hint">
        {message?.text}
      </p>
    </form>
  );
}

export function ClientOffboardForm() {
  const [slug, setSlug] = useState("");
  const [confirmSlug, setConfirmSlug] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setMessage(null);
    setError(null);
    try {
      const result = await offboardProjectAction({ slug, confirmSlug });
      if (result.ok) {
        setMessage({ ok: true, text: result.message });
        setSlug("");
        setConfirmSlug("");
      } else {
        setMessage({ ok: false, text: result.message });
        setError(result.fields.confirmSlug ?? null);
      }
    } catch {
      setMessage({ ok: false, text: "The project could not be archived. Try again in a moment." });
    } finally {
      setPending(false);
    }
  }

  return (
    <form aria-label="Archive a client project" onSubmit={onSubmit} noValidate>
      <p className="hint">Archiving keeps the history and removes the secret and connection references of the project.</p>
      <p>
        <label htmlFor="offboard-slug">Project slug to archive</label>{" "}
        <input id="offboard-slug" name="slug" type="text" value={slug} onChange={(e) => setSlug(e.target.value)} />
      </p>
      <p>
        <label htmlFor="offboard-confirm">Type the slug again to confirm</label>{" "}
        <input
          id="offboard-confirm"
          name="confirmSlug"
          type="text"
          value={confirmSlug}
          onChange={(e) => setConfirmSlug(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? "offboard-confirm-error" : undefined}
        />
        {error && (
          <span id="offboard-confirm-error" className="hint" role="alert">
            {error}
          </span>
        )}
      </p>
      <button className="btn" type="submit" aria-disabled={pending}>
        {pending ? "Archiving..." : "Archive project"}
      </button>
      <p role="status" className="hint">
        {message?.text}
      </p>
    </form>
  );
}
