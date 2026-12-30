import { describe, expect, it } from "vitest";
import {
  accessForStep,
  canEditOnboardingDraft,
  canManageMembers,
  isProjectSlug,
  memberListState,
  nextStep,
  onboardingHref,
  parseStep,
  PENDING_INTEGRATIONS,
  previousStep,
  stepStatuses,
  targetSummary,
  validateOnboardingDraft,
  withProject,
} from "./onboarding";

describe("parseStep", () => {
  it("keeps the three known steps", () => {
    expect(parseStep("project")).toBe("project");
    expect(parseStep("members")).toBe("members");
    expect(parseStep("connect")).toBe("connect");
  });

  it("falls back to the first step for unknown, empty or missing values", () => {
    expect(parseStep("review")).toBe("project");
    expect(parseStep("")).toBe("project");
    expect(parseStep(undefined)).toBe("project");
    expect(parseStep(null)).toBe("project");
    expect(parseStep("MEMBERS")).toBe("project");
  });
});

describe("step order", () => {
  it("moves forward and back, and stops at both ends", () => {
    expect(nextStep("project")).toBe("members");
    expect(nextStep("members")).toBe("connect");
    expect(nextStep("connect")).toBeNull();
    expect(previousStep("connect")).toBe("members");
    expect(previousStep("members")).toBe("project");
    expect(previousStep("project")).toBeNull();
  });
});

describe("project slug and links", () => {
  it("accepts only slugs the create form and the API accept", () => {
    expect(isProjectSlug("demo-1")).toBe(true);
    expect(isProjectSlug("Demo")).toBe(false);
    expect(isProjectSlug("a b")).toBe(false);
    expect(isProjectSlug("../etc")).toBe(false);
    expect(isProjectSlug("")).toBe(false);
    expect(isProjectSlug(null)).toBe(false);
    expect(isProjectSlug(undefined)).toBe(false);
  });

  it("adds the project with ? or & depending on the path", () => {
    expect(withProject("/accounts", "demo")).toBe("/accounts?project=demo");
    expect(withProject("/onboarding?step=members", "demo")).toBe("/onboarding?step=members&project=demo");
  });

  it("encodes the slug in the project query", () => {
    expect(withProject("/accounts", "a/b")).toBe("/accounts?project=a%2Fb");
  });

  it("builds a step URL with the project only when the slug is valid", () => {
    expect(onboardingHref("project")).toBe("/onboarding?step=project");
    expect(onboardingHref("members", "demo")).toBe("/onboarding?step=members&project=demo");
    expect(onboardingHref("connect", "Bad Slug")).toBe("/onboarding?step=connect");
    expect(onboardingHref("connect", null)).toBe("/onboarding?step=connect");
  });
});

describe("accessForStep", () => {
  it("lets the first step run without a project", () => {
    expect(accessForStep("project", null)).toEqual({ ok: true });
  });

  it("sends the later steps back to the first step without a valid project", () => {
    expect(accessForStep("members", null)).toEqual({ ok: false, redirectTo: "project" });
    expect(accessForStep("connect", "Not Valid")).toEqual({ ok: false, redirectTo: "project" });
  });

  it("opens the later steps when a valid project is given", () => {
    expect(accessForStep("members", "demo")).toEqual({ ok: true });
    expect(accessForStep("connect", "demo")).toEqual({ ok: true });
  });
});

describe("stepStatuses", () => {
  it("marks earlier steps done, the current one current and later ones not started", () => {
    const statuses = stepStatuses("members").map((step) => step.status);
    expect(statuses).toEqual(["done", "current", "todo"]);
  });

  it("marks the first step as current when nothing is done yet", () => {
    expect(stepStatuses("project").map((step) => step.status)).toEqual(["current", "todo", "todo"]);
  });

  it("marks every earlier step done on the last step", () => {
    expect(stepStatuses("connect").map((step) => step.status)).toEqual(["done", "done", "current"]);
  });
});

describe("canManageMembers", () => {
  it("allows only project admins", () => {
    expect(canManageMembers("admin")).toBe(true);
    for (const role of ["viewer", "requester", "approver", "auditor", "", null, undefined]) {
      expect(canManageMembers(role)).toBe(false);
    }
  });
});

describe("memberListState", () => {
  it("reports an error when the API call failed, whatever the count", () => {
    expect(memberListState(0, false)).toEqual({ kind: "error" });
    expect(memberListState(3, false)).toEqual({ kind: "error" });
  });

  it("reports empty for a successful call with no rows", () => {
    expect(memberListState(0, true)).toEqual({ kind: "empty" });
  });

  it("reports the exact count for a successful call with rows", () => {
    expect(memberListState(1, true)).toEqual({ kind: "ready", count: 1 });
    expect(memberListState(4, true)).toEqual({ kind: "ready", count: 4 });
  });
});

describe("targetSummary", () => {
  it("is empty when the caller sees no environment", () => {
    expect(targetSummary(0)).toEqual({ kind: "empty" });
  });

  it("uses the singular for one environment and the plural otherwise", () => {
    expect(targetSummary(1)).toEqual({ kind: "ready", count: 1, message: "1 environment visible to you in this project." });
    expect(targetSummary(3)).toEqual({ kind: "ready", count: 3, message: "3 environments visible to you in this project." });
  });
});

describe("canEditOnboardingDraft", () => {
  it("allows only project admins", () => {
    expect(canEditOnboardingDraft("admin")).toBe(true);
    for (const role of ["viewer", "requester", "approver", "auditor", "", null, undefined]) {
      expect(canEditOnboardingDraft(role)).toBe(false);
    }
  });
});

describe("validateOnboardingDraft", () => {
  it("requires a name and keeps the description within 500 characters", () => {
    expect(validateOnboardingDraft({ name: "  ", description: "" })).toEqual({
      name: "Enter a name of up to 120 characters.",
    });
    expect(validateOnboardingDraft({ name: "Demo", description: "x".repeat(501) })).toEqual({
      description: "Keep the description under 500 characters.",
    });
    expect(validateOnboardingDraft({ name: "Demo", description: "Notes" })).toEqual({});
  });
});

describe("PENDING_INTEGRATIONS", () => {
  it("lists unfinished wizard work, each with an id, title and reason", () => {
    expect(PENDING_INTEGRATIONS.length).toBeGreaterThan(0);
    const ids = new Set<string>();
    for (const item of PENDING_INTEGRATIONS) {
      expect(item.title.length).toBeGreaterThan(0);
      expect(item.reason.length).toBeGreaterThan(0);
      expect(item.reason).not.toMatch(/There is no endpoint/i);
      expect(ids.has(item.id)).toBe(false);
      ids.add(item.id);
    }
  });

  it("does not claim target or stack creation is finished in the wizard", () => {
    const ids = PENDING_INTEGRATIONS.map((item) => item.id);
    expect(ids).toContain("target-registration");
    expect(ids).toContain("stack-definition");
  });
});
