"use client";

// MCP token rotation form (I03). The current token is a write-only field: it is cleared after every submit and is never
// shown again. The new token appears once, in a read-only field, until the operator hides it. Nothing is stored.
import { useState, type FormEvent } from "react";
import { rotateMcpTokenAction } from "@/app/platform/mcp-token/actions";

type Rotated = { newToken: string; oldSessionsRefused: boolean };

export function RotateTokenForm() {
  const [current, setCurrent] = useState("");
  const [pending, setPending] = useState(false);
  const [rotated, setRotated] = useState<Rotated | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setMessage(null);
    setFieldError(null);
    setRotated(null);
    const value = current;
    setCurrent("");
    try {
      const result = await rotateMcpTokenAction({ current: value });
      if (result.ok) {
        setRotated({ newToken: result.newToken, oldSessionsRefused: result.oldSessionsRefused });
      } else {
        setMessage(result.message);
        setFieldError(result.fields.current ?? null);
      }
    } catch {
      setMessage("The token could not be rotated. Try again in a moment.");
    } finally {
      setPending(false);
    }
  }

  function hide() {
    setRotated(null);
    setMessage("The new token is hidden. If you did not copy it, rotate again.");
  }

  return (
    <>
      <form aria-label="Rotate the MCP token" onSubmit={onSubmit} noValidate>
        <p>
          <label htmlFor="current-token">Current token</label>{" "}
          <input
            id="current-token"
            name="current"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            aria-invalid={fieldError ? true : undefined}
            aria-describedby={fieldError ? "current-token-error" : undefined}
          />
          {fieldError && (
            <span id="current-token-error" className="hint" role="alert">
              {fieldError}
            </span>
          )}
        </p>
        <button className="btn primary" type="submit" aria-disabled={pending}>
          {pending ? "Rotating..." : "Rotate token"}
        </button>
      </form>

      {rotated && (
        <section aria-labelledby="new-token-title" aria-live="polite">
          <h2 id="new-token-title">New token</h2>
          <p className="notice warn">Copy this token now. It is shown once and is not kept on this page.</p>
          <p>
            <label htmlFor="new-token">New token (read only)</label>{" "}
            <input id="new-token" type="text" readOnly value={rotated.newToken} onFocus={(e) => e.currentTarget.select()} />
          </p>
          <p className="hint">
            {rotated.oldSessionsRefused
              ? "Agent sessions that used the old token are refused now. Enroll each Cursor agent again with the new token."
              : "Agent sessions that used the old token are still accepted. Check the agent list before you continue."}
          </p>
          <button className="btn" type="button" onClick={hide}>
            Hide the new token
          </button>
        </section>
      )}

      <p role="status" className="hint">
        {message}
      </p>
    </>
  );
}
