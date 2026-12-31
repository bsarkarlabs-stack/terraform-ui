"use client";

// Connect Cursor (per project). The project admin turns MCP access on for this project, then creates a single-use
// enrollment code. The code is shown once. The MCP address comes from this installation's settings, never from a
// hardcoded value. The bearer token is never shown here: the admin keeps it in the installation's own .env.
import { useState } from "react";
import { createEnrollmentAction, rotateAgentAction, setMcpAccessAction } from "@/app/agents/connect-actions";
import type { McpAccessOut } from "@/lib/api/mcp-access";
import { Notice, useSubmit } from "@/components/FormState";
import { checkMcpUrl } from "@/lib/mcp-url";

export function ConnectCursorPanel({ slug, initial, mcpUrl }: { slug: string; initial: McpAccessOut; mcpUrl: string }) {
  const [enabled, setEnabled] = useState(initial.enabled);
  const [agents] = useState(initial.agents);
  const [unused, setUnused] = useState(initial.unused_enrollment_codes);
  const [code, setCode] = useState<{ value: string; credential: string; expires: string } | null>(null);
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
        setCode({ value: result.data.code, credential: result.data.session_credential, expires: result.data.expires_at });
        setUnused((count) => count + 1);
        return { ok: true };
      },
      "Enrollment code created. Copy it now: it is shown once.",
    );
  }

  function rotate(agentName: string) {
    void run(
      async () => {
        const result = await rotateAgentAction({ slug, agentName });
        if (!result.ok) return result;
        setCode({ value: result.data.code, credential: result.data.session_credential, expires: result.data.expires_at });
        return { ok: true };
      },
      `${agentName} was rotated. Its old credential no longer works. Copy the new code and credential now: they are shown once.`,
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

  const transport = checkMcpUrl(mcpUrl);
  const snippet = JSON.stringify(
    {
      mcpServers: {
        "sbe-infrastructure": {
          url: mcpUrl,
          headers: {
            // Environment references: the values live in your own environment, never in this snippet.
            // SBE_MCP_TOKEN is this installation's token (from its .env). SBE_AGENT_SESSION is the session credential
            // shown once above. Cursor's support for ${env:NAME} must be confirmed in your Cursor version.
            Authorization: "Bearer ${env:SBE_MCP_TOKEN}",
            "x-sbe-agent-session": "${env:SBE_AGENT_SESSION}",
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
              <label htmlFor="cc-credential">Session credential (shown once, for the x-sbe-agent-session header)</label>
              <input id="cc-credential" readOnly value={code.credential} onFocus={(e) => e.currentTarget.select()} />
              <button type="button" onClick={() => copy("credential", code.credential)}>
                Copy credential
              </button>
              <p className="hint">Expires at {new Date(code.expires).toLocaleString()}.</p>
            </div>
          ) : null}
        </div>
      ) : (
        <p className="hint">Turn on Cursor access before creating a code.</p>
      )}

      <h3>Step 2: Set up Cursor</h3>
      {transport.ok ? (
        <>
          <p className="hint">
        Set SBE_MCP_TOKEN and SBE_AGENT_SESSION in your environment, then paste this. Confirm the format against your
        Cursor version. Address for this installation:
      </p>
          <textarea aria-label="Cursor MCP settings" readOnly rows={10} value={snippet} onFocus={(e) => e.currentTarget.select()} />
          <button type="button" onClick={() => copy("settings", snippet)}>
            Copy settings
          </button>
        </>
      ) : (
        <p className="alert warn" role="alert">
          {transport.reason} The settings are not shown until the address is safe.
        </p>
      )}
      {copied ? <p className="hint">{copied}</p> : null}

      <h3>Step 3: Check the connection</h3>
      {agents.length === 0 ? (
        <p className="hint">No Cursor agent has registered for this project yet. Start Cursor, then reload this page.</p>
      ) : (
        <ul>
          {agents.map((agent) => (
            <li key={`${agent.agent_name}-${agent.expires_at}`}>
              {agent.agent_name}: {agent.revoked_at ? "revoked" : agent.status}, last seen{" "}
              {new Date(agent.last_heartbeat_at).toLocaleString()}{" "}
              {agent.revoked_at ? null : (
                <button type="button" onClick={() => rotate(agent.agent_name)} disabled={pending}>
                  Rotate {agent.agent_name}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      <Notice message={message} success={success} />
    </section>
  );
}
