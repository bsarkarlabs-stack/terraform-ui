import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BranchPanel } from "./branch-panel";

describe("BranchPanel", () => {
  it("shows the selected base, the feature branch, the base commit and the mode", () => {
    const html = renderToStaticMarkup(
      <BranchPanel
        info={{
          baseBranch: "release/2027.1",
          baseSha: "9e6f3d2aa11bb22cc33dd44ee55ff66778899aa0",
          featureBranch: "feature/2027-01-01-req-0a1b2c3d-add-subnet",
          workspaceMode: "worktree",
          workspaceFolder: "req-0a1b2c3d",
        }}
      />,
    );
    expect(html).toContain("release/2027.1");
    expect(html).toContain("9e6f3d2aa11bb22cc33dd44ee55ff66778899aa0");
    expect(html).toContain("feature/2027-01-01-req-0a1b2c3d-add-subnet");
    expect(html).toContain("Git worktree of the source checkout");
    expect(html).toContain("req-0a1b2c3d");
  });

  it("says when no claim holds the workspace and never shows a source path", () => {
    const html = renderToStaticMarkup(
      <BranchPanel
        info={{ baseBranch: "main", baseSha: null, featureBranch: null, workspaceMode: null, workspaceFolder: null }}
      />,
    );
    expect(html).toContain("No claim holds a workspace for this request now");
    expect(html).toContain("Not created yet");
    expect(html).not.toMatch(/[A-Za-z]:\\|\/home\/|\/srv\//);
  });
});
