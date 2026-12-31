import { DefinitionList, EmptyState } from "@/components/ui";

// E02, dashboard side: the Cursor-side view of one request. Read-only. Data comes from
// GET /api/v1/projects/{slug}/requests/{code}/cursor-context, which the request page fetches and passes in as `view`.
// It shows names, the stack folder, the base, changed file names and progress lines. It never shows a patch, a secret,
// a lease token or a configuration value.

export type CursorProgressLine = {
  message: string;
  percent: number | null;
  agent: string;
  at: string;
};

export type CursorContextView = {
  code: string;
  origin: string;
  state: string;
  target_key: string;
  created_by_agent: string | null;
  lease_holder: string | null;
  stack_directory: string | null;
  revision_sequence: number | null;
  base_ref: string | null;
  changed_files: string[];
  validation_status: string | null;
  progress: CursorProgressLine[];
};

function originLabel(view: CursorContextView): string {
  if (view.origin === "cursor") return `Cursor, created by ${view.created_by_agent ?? "an agent"}`;
  return "Dashboard";
}

function revisionLabel(view: CursorContextView): string {
  if (view.revision_sequence === null) return "No code submitted yet";
  return `Revision ${view.revision_sequence} on base ${view.base_ref ?? "unknown"}`;
}

export function CursorContextPanel({ view }: { view: CursorContextView }) {
  return (
    <section aria-labelledby="cursor-context-heading">
      <h2 id="cursor-context-heading">Cursor context</h2>
      <p className="muted">Read-only. Shows what the Cursor side did on this request.</p>
      <DefinitionList
        items={[
          ["Origin", originLabel(view)],
          ["Holding agent", view.lease_holder ?? "None"],
          ["Target", view.target_key],
          ["Stack folder", view.stack_directory ?? "Not set"],
          ["Revision", revisionLabel(view)],
          ["Validation", view.validation_status ?? "Not run"],
        ]}
      />
      <h3>Changed files</h3>
      {view.changed_files.length === 0 ? (
        <p>No files changed yet.</p>
      ) : (
        <ul>
          {view.changed_files.map((file) => (
            <li key={file}>
              <code>{file}</code>
            </li>
          ))}
        </ul>
      )}
      <h3>Progress</h3>
      {view.progress.length === 0 ? (
        <EmptyState title="No progress lines yet">The agent has not reported progress on this request.</EmptyState>
      ) : (
        <ol>
          {view.progress.map((line, index) => (
            <li key={`${line.at}-${index}`}>
              <time dateTime={line.at}>{line.at}</time> {line.agent}
              {line.percent === null ? "" : `, ${line.percent}%`}: {line.message}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
