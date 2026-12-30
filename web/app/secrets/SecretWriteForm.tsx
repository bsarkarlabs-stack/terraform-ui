"use client";

// Write-only form: the value field is cleared after submit and is never shown again.
import { useState, type FormEvent } from "react";
import { writeSecretAction } from "./actions";
import { Alert } from "@/components/ui";

export function SecretWriteForm({ slug }: { slug: string }) {
  const [reference, setReference] = useState("");
  const [value, setValue] = useState("");
  const [fingerprint, setFingerprint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const submitted = value;
    setValue("");
    const result = await writeSecretAction({ slug, reference, value: submitted });
    setPending(false);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setFingerprint(result.fingerprint);
    setReference("");
  }

  return (
    <form onSubmit={onSubmit} autoComplete="off">
      <div className="field">
        <label htmlFor="secret-reference">Reference name</label>
        <input
          id="secret-reference"
          name="reference"
          value={reference}
          onChange={(event) => setReference(event.target.value)}
          autoComplete="off"
        />
      </div>
      <div className="field">
        <label htmlFor="secret-value">Secret value</label>
        <input
          id="secret-value"
          name="value"
          type="password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          autoComplete="new-password"
        />
      </div>
      <button className="btn" type="submit" disabled={pending}>
        Store secret
      </button>
      {error && <Alert tone="error">{error}</Alert>}
      {fingerprint && (
        <Alert tone="success">
          Stored. Fingerprint: <code>{fingerprint}</code>
        </Alert>
      )}
    </form>
  );
}
