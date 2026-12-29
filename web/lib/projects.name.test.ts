import { describe, expect, it } from "vitest";
import { selectedProjectName } from "./projects";

// T-C13 DEF-12: the project switcher is narrow and cuts long names, so its title carries the full name.
describe("selectedProjectName", () => {
  const projects = [
    { slug: "e2e-c10-empty-my8gs4y8", name: "E2E C10 empty my8gs4y8 with a much longer project name" },
    { slug: "demo", name: "Demo project" },
  ];

  it("returns the full name of the selected project, not a truncated copy", () => {
    expect(selectedProjectName(projects, "e2e-c10-empty-my8gs4y8")).toBe(
      "E2E C10 empty my8gs4y8 with a much longer project name",
    );
  });

  it("returns an empty string when no project matches", () => {
    expect(selectedProjectName(projects, "missing")).toBe("");
    expect(selectedProjectName([], "demo")).toBe("");
  });
});
