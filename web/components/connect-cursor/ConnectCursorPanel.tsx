"use client";

// Connect Cursor (per project). The project admin turns MCP access on for this project, then creates a single-use
// enrollment code. The code is shown once. The MCP address comes from this installation's settings, never from a
// hardcoded value. The bearer token is never shown here: the admin keeps it in the installation's own .env.
import { useState } from "react";
import { createEnrollmentAction, setMcpAccessAction } from "@/app/agents/connect-actions";
import type { McpAccessOut } from "@/lib/api/mcp-access";
import { Notice, useSubmit } from "@/components/FormState";

export function ConnectCursorPanel({ slug, initial, mcpUrl }: { slug: string; initial: McpAccessOut; mcpUrl: string }) {
  const [enabled, setEnabled] = useState(initial.enabled);
  const [agents] = useState(initial.agents);
  const [unused, setUnused] = useState(initial.unused_enrollment_codes);
  const [code, setCode] = useState<{ value: string; expires: string } | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const { pending, message, success, run } = useSubmit();

  function toggle() {
    void run(
      async () => {
        const result = await setMcpAccessAction({ slug, enabled: !enabled });
        if (!result.ok) return result;
        setEnabled(result.data.enabled);
        if (!result.data.enabled) setCode(null);
        return { ok: true };
      },
      enabled ? "Cursor access is off for this project." : "Cursor access is on for this project.",
    );
  }

  function createCode() {
    void run(
      async () => {
        const result = await createEnrollmentAction({ slug });
        if (!result.ok) return result;
        setCode({ value: result.data.code, expires: result.data.expires_at });
        setUnused((count) => count + 1);
        return { ok: true };
      },
      "Enrollment code created. Copy it now: it is shown once.",
    );
  }

  async function copy(label: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(label);
    } catch {
      setCopied("Copy failed. Select the text and copy it by hand.");
    }
  }

  const snippet = JSON.stringify(
    {
      mcpServers: {
        "sbe-infrastructure": {
          url: mcpUrl,
          headers: {
            Authorization: "Bearer <token from this installation's .env>",
            "x-sbe-agent-session": "<a random credential you create for this Cursor>",
          },
        },
      },
    },
    null,
    2,
  );

  return (
    <section aria-labelledby="connect-cursor">
      <h2 id="connect-cursor">Connect Cursor</h2>
      <p className="hint">
        Each installation connects its own Cursor. Nothing here uses a shared account.
      </p>

      <p>
        Cursor access for this project: <strong>{enabled ? "On" : "Off"}</strong>
      </p>
      <button type="button" onClick={toggle} disabled={pending}>
        {enabled ? "Turn off Cursor access" : "Turn on Cursor access"}
      </button>

      {enabled ? (
        <div>
          <p className="hint">Single-use codes, valid for 24 hours. Unused codes waiting: {unused}.</p>
          <button type="button" onClick={createCode} disabled={pending}>
            Create enrollment code
          </button>
          {code ? (
            <div>
              <label htmlFor="cc-code">Enrollment code (shown once)</label>
              <input id="cc-code" readOnly value={code.value} onFocus={(e) => e.currentTarget.select()} />
              <button type="button" onClick={() => copy("code", code.value)}>
                Copy code
              </button>
              <p className="hint">Expires at {new Date(code.expires).toLocaleString()}.</p>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="hint">Turn on Cursor access before creating a code.</p>
      )}

      <h3>Cursor MCP settings</h3>
      <p className="hint">Format to confirm against your Cursor version. Address for this installation:</p>
      <textarea aria-label="Cursor MCP settings" readOnly rows={10} value={snippet} onFocus={(e) => e.currentTarget.select()} />
      <button type="button" onClick={() => copy("settings", snippet)}>
        Copy settings
      </button>
      {copied ? <p className="hint">{copied}</p> : null}

      <h3>Registered agents</h3>
      {agents.length === 0 ? (
        <p className="hint">No Cursor agent has registered for this project yet.</p>
      ) : (
        <ul>
          {agents.map((agent) => (
            <li key={`${agent.agent_name}-${agent.expires_at}`}>
              {agent.agent_name}: {agent.revoked_at ? "revoked" : agent.status}, last seen{" "}
              {new Date(agent.last_heartbeat_at).toLocaleString()}
            </li>
          ))}
        </ul>
      )}

      <Notice message={message} success={success} />
    </section>
  );
}
