// Branches of the request's last claim: the dashboard-selected base, the feature branch created from it, the base
// commit, and the workspace mode. Read only. Names and commit SHAs only; no source path is ever shown here.

export type BranchInfo = {
  baseBranch: string;
  baseSha: string | null;
  featureBranch: string | null;
  workspaceMode: string | null;
  workspaceFolder: string | null;
};

const MODE_LABEL: Record<string, string> = {
  isolated: "Isolated workspace (own clone)",
  worktree: "Git worktree of the source checkout",
};

export function BranchPanel({ info }: { info: BranchInfo }) {
  return (
    <section aria-labelledby="branch-heading">
      <h2 id="branch-heading">Branches</h2>
      <dl>
        <dt>Base branch (selected on the target)</dt>
        <dd>
          <code>{info.baseBranch}</code>
        </dd>
        <dt>Base commit</dt>
        <dd>{info.baseSha ? <code>{info.baseSha}</code> : "Not recorded"}</dd>
        <dt>Feature branch</dt>
        <dd>{info.featureBranch ? <code>{info.featureBranch}</code> : "Not created yet"}</dd>
        <dt>Workspace mode</dt>
        <dd>{info.workspaceMode ? (MODE_LABEL[info.workspaceMode] ?? info.workspaceMode) : "Not recorded"}</dd>
        <dt>Workspace folder</dt>
        <dd>
          {info.workspaceFolder ? (
            <code>{info.workspaceFolder}</code>
          ) : (
            "No claim holds a workspace for this request now"
          )}
        </dd>
      </dl>
    </section>
  );
}
