"use client";

// Claimed workspace of a request: the folder path, a copy button, and "Open in Cursor" when this installation has a
// host folder configured (same machine as Cursor). Read only. Nothing here changes the workspace.

import { useState } from "react";
import type { WorkspaceLinks } from "@/lib/workspace-links";

export function WorkspacePanel({ links }: { links: WorkspaceLinks }) {
  const [copied, setCopied] = useState<string | null>(null);
  const copyText = links.absolutePath ?? links.relativePath;

  async function copy() {
    try {
      await navigator.clipboard.writeText(copyText);
      setCopied("Copied.");
    } catch {
      setCopied("Copy failed. Select the path and copy it by hand.");
    }
  }

  return (
    <section aria-labelledby="workspace-heading">
      <h2 id="workspace-heading">Workspace</h2>
      <p>
        <code>{copyText}</code>
      </p>
      <div>
        <button type="button" onClick={copy}>
          Copy workspace path
        </button>
        {links.cursorUrl ? (
          <>
            {" "}
            <a href={links.cursorUrl}>Open in Cursor</a>
          </>
        ) : (
          <p>Open in Cursor is available only on the same machine as the installation, with SBE_HOST_WORK_DIR set.</p>
        )}
      </div>
      {copied ? <p role="status">{copied}</p> : null}
    </section>
  );
}
