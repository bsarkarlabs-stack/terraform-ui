"use client";

// Choose how a claim works in the source: an isolated clone (default) or a git worktree of the linked source.
// The base is always the branch selected on the target. The choice applies to the next claim.

import { useState, useTransition } from "react";
import { setWorkspaceModeAction } from "@/app/agents/workspace-mode-actions";
import type { WorkspaceMode } from "@/lib/api/workspace-mode";

const OPTIONS: { value: WorkspaceMode; label: string; help: string }[] = [
  {
    value: "isolated",
    label: "Isolated workspace (default)",
    help: "Each claim gets its own clone of the linked source. Your checkout is never used.",
  },
  {
    value: "worktree",
    label: "Git worktree of the linked source",
    help: "Each claim is a git worktree on the feature branch. Your checkout's files and current branch are not touched.",
  },
];

export function WorkspaceModeForm({ slug, initial }: { slug: string; initial: WorkspaceMode }) {
  const [mode, setMode] = useState<WorkspaceMode>(initial);
  const [saved, setSaved] = useState<WorkspaceMode>(initial);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();

  function save() {
    startTransition(async () => {
      const result = await setWorkspaceModeAction({ slug, mode });
      if (result.ok) {
        setSaved(result.mode);
        setMessage("Saved. The next claim uses this mode.");
      } else {
        setMessage(result.message);
      }
    });
  }

  return (
    <section aria-labelledby="workspace-mode-heading">
      <h2 id="workspace-mode-heading">Workspace mode</h2>
      <fieldset>
        <legend>How claims work in your source (Optional)</legend>
        {OPTIONS.map((option) => (
          <div key={option.value}>
            <label>
              <input
                type="radio"
                name="workspace-mode"
                value={option.value}
                checked={mode === option.value}
                onChange={() => setMode(option.value)}
              />{" "}
              {option.label}
            </label>
            <p>{option.help}</p>
          </div>
        ))}
      </fieldset>
      <p>
        Base branch: the branch selected on the target. Feature branch: created from that base at each claim.
      </p>
      <button type="button" onClick={save} disabled={pending || mode === saved}>
        {pending ? "Saving..." : "Save workspace mode"}
      </button>
      {message ? <p role="status">{message}</p> : null}
    </section>
  );
}
