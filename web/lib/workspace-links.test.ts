import { describe, expect, it } from "vitest";
import { workspaceLinks } from "./workspace-links";

const CODE = "req-0a1b2c3d";

describe("workspaceLinks", () => {
  it("shows only the relative path when no host folder is set", () => {
    expect(workspaceLinks(CODE, "")).toEqual({ relativePath: `work/${CODE}`, absolutePath: null, cursorUrl: null });
    expect(workspaceLinks(CODE, null)?.cursorUrl).toBeNull();
  });

  it("builds the Windows host path and a cursor link for a valid absolute folder", () => {
    const links = workspaceLinks(CODE, "d:\\github-bhupendralabs-slack\\terraform-ui\\work\\");
    expect(links?.absolutePath).toBe(`d:\\github-bhupendralabs-slack\\terraform-ui\\work\\${CODE}`);
    expect(links?.cursorUrl).toBe(`cursor://file/d:/github-bhupendralabs-slack/terraform-ui/work/${CODE}`);
  });

  it("builds a POSIX path link", () => {
    expect(workspaceLinks(CODE, "/home/me/sbe/work")?.cursorUrl).toBe(`cursor://file/home/me/sbe/work/${CODE}`);
  });

  it("refuses a relative or traversing host folder, and a folder name that is not a request code", () => {
    expect(workspaceLinks(CODE, "work")?.cursorUrl).toBeNull();
    expect(workspaceLinks(CODE, "/srv/../etc")?.cursorUrl).toBeNull();
    expect(workspaceLinks("../etc", "/srv/work")).toBeNull();
    expect(workspaceLinks("req-XYZ", "/srv/work")).toBeNull();
  });
});
