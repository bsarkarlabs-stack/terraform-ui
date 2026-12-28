import { describe, expect, it } from "vitest";
import { requests } from "./mock-data";
import {
  filterRequests,
  isOpen,
  lookupProject,
  projectHref,
  projectRequests,
  projectRuns,
  projectTargets,
} from "./projects";

describe("lookupProject", () => {
  it("uses the default project when no id is given", () => {
    expect(lookupProject(undefined)).toEqual({ project: expect.objectContaining({ id: "sbe" }) });
  });

  it("reports an unknown id instead of replacing it", () => {
    expect(lookupProject("nope")).toEqual({ unknownId: "nope" });
  });
});

describe("project scoping", () => {
  it("keeps each project's requests and targets separate", () => {
    expect(projectRequests("demo-app").map((r) => r.id)).toEqual(["req-0007"]);
    expect(projectTargets("demo-app").map((t) => t.id)).toEqual(["demo-uat"]);
    expect(projectRequests("onboarding-template")).toEqual([]);
  });

  it("finds runs through their requests", () => {
    const ids = projectRuns("sbe").map((r) => r.requestId);
    expect(ids.every((id) => projectRequests("sbe").some((r) => r.id === id))).toBe(true);
    expect(projectRuns("demo-app")).toEqual([]);
  });
});

describe("filterRequests", () => {
  it("returns everything for no filter or 'all'", () => {
    expect(filterRequests(requests, undefined)).toHaveLength(requests.length);
    expect(filterRequests(requests, "all")).toHaveLength(requests.length);
  });

  it("returns only open requests for 'open'", () => {
    const open = filterRequests(requests, "open");
    expect(open.length).toBeGreaterThan(0);
    expect(open.every(isOpen)).toBe(true);
  });

  it("filters by an exact state", () => {
    expect(filterRequests(requests, "Rejected").map((r) => r.id)).toEqual(["req-0005"]);
  });
});

describe("projectHref", () => {
  it("adds the project with ? or & depending on the path", () => {
    expect(projectHref("/inventory", "demo-app")).toBe("/inventory?project=demo-app");
    expect(projectHref("/inventory?type=vpc", "sbe")).toBe("/inventory?type=vpc&project=sbe");
  });
});
