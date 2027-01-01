"use client";

// Wizard: pick a named local source and read its branches, commits, last change, stacks and modules. Read only.
// The picker shows names only. Choosing a stack fills the Terraform folder; nothing here writes to the source.

import { useEffect, useState } from "react";
import { listSourceNamesAction, sourceOverviewAction } from "@/app/projects/wizard/source-actions";
import type { SourceOverview as Overview } from "@/lib/api/source-overview";

export function useSourceNames(): string[] | null {
  const [names, setNames] = useState<string[] | null>(null);
  useEffect(() => {
    let live = true;
    listSourceNamesAction().then((result) => {
      if (live) setNames(result.ok ? result.names : []);
    });
    return () => {
      live = false;
    };
  }, []);
  return names;
}

export function SourceOverview({
  sourceName,
  branch,
  mode,
  onBranch,
  onStack,
}: {
  sourceName: string;
  branch: string | null;
  mode: "git" | "stacks";
  onBranch?: (branch: string) => void;
  onStack?: (folder: string) => void;
}) {
  // The result is kept with the key it was read for, so a stale answer never shows for a newer choice.
  const key = `${sourceName}\u0000${branch ?? ""}`;
  const [loaded, setLoaded] = useState<{ key: string; data: Overview | null; message: string | null } | null>(null);

  useEffect(() => {
    let live = true;
    sourceOverviewAction({ sourceName, branch }).then((result) => {
      if (!live) return;
      setLoaded(result.ok ? { key, data: result.data, message: null } : { key, data: null, message: result.message });
    });
    return () => {
      live = false;
    };
    // key already encodes sourceName and branch
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const current = loaded && loaded.key === key ? loaded : null;
  if (current?.message) return <p role="alert">{current.message}</p>;
  const data = current?.data ?? null;
  if (!data) return <p>Reading the source...</p>;

  if (mode === "stacks") {
    return (
      <section aria-labelledby="stacks-heading">
        <h3 id="stacks-heading">Terraform stacks on {data.branch ?? "this branch"}</h3>
        {data.stacks.length === 0 ? <p>No Terraform stack was found on this branch.</p> : null}
        <ul>
          {data.stacks.map((folder) => (
            <li key={folder}>
              <code>{folder}</code>{" "}
              {onStack ? (
                <button type="button" onClick={() => onStack(folder)}>
                  Use this folder
                </button>
              ) : null}
            </li>
          ))}
        </ul>
        <h3>Modules</h3>
        {data.modules.length === 0 ? <p>No local module was found.</p> : null}
        <ul>
          {data.modules.map((folder) => (
            <li key={folder}>
              <code>{folder}</code>
            </li>
          ))}
        </ul>
      </section>
    );
  }

  return (
    <section aria-labelledby="source-heading">
      <h3 id="source-heading">Source: {sourceName}</h3>
      <label>
        Branch to read{" "}
        <select value={data.branch ?? ""} onChange={(e) => onBranch?.(e.target.value)}>
          {data.branches.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <h4>Recent commits</h4>
      {data.commits.length === 0 ? <p>No commits.</p> : null}
      <ul>
        {data.commits.map((commit) => (
          <li key={commit.sha}>
            <code>{commit.sha}</code> {commit.subject} <small>{commit.committed_at}</small>
          </li>
        ))}
      </ul>
      <h4>Latest change</h4>
      {data.last_change.length === 0 ? <p>No file changes in the latest commit.</p> : null}
      <ul>
        {data.last_change.map((row) => (
          <li key={row.path}>
            <code>{row.path}</code> +{row.added ?? "binary"} −{row.deleted ?? "binary"}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function SourcePicker({
  names,
  value,
  onChange,
}: {
  names: string[] | null;
  value: string;
  onChange: (name: string) => void;
}) {
  if (names === null) return <p>Loading local sources...</p>;
  return (
    <label>
      Local source (Optional){" "}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Not linked</option>
        {names.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
