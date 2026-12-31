import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceModeForm } from "./workspace-mode-form";

vi.mock("@/app/agents/workspace-mode-actions", () => ({
  setWorkspaceModeAction: vi.fn(async () => ({ ok: true, mode: "isolated" })),
}));

describe("WorkspaceModeForm", () => {
  it("offers both modes, marks the current one, and says the base is the selected branch", () => {
    const html = renderToStaticMarkup(<WorkspaceModeForm slug="proj-demo" initial="worktree" />);
    expect(html).toContain("Isolated workspace (default)");
    expect(html).toContain("Git worktree of the linked source");
    const inputs = html.match(/<input[^>]*>/g) ?? [];
    const checked = inputs.filter((tag) => /\schecked/.test(tag)).map((tag) => /value="([a-z]+)"/.exec(tag)?.[1]);
    expect(checked).toEqual(["worktree"]);
    expect(html).toContain("the branch selected on the target");
    expect(html).toContain("(Optional)");
  });
});
