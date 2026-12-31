import { describe, expect, it, vi } from "vitest";

vi.mock("./api/client", () => ({
  apiGet: vi.fn(async () => ({ ok: true, data: {} })),
  apiPost: vi.fn(async () => ({ ok: true, data: { project_slug: "acme-a", digest: "a", activated_target_keys: [] } })),
  segment: (value: string) => value,
}));

import { apiGet, apiPost } from "./api/client";
import {
  activateTargets,
  activationStatusText,
  canActivateKeys,
  changeSummary,
  getActivationPreview,
  refusalText,
  routeSummary,
  type ActivationPreview,
  type ActivationRoute,
} from "./project-activation";

const preview: ActivationPreview = {
  project_slug: "acme-a",
  digest: "a".repeat(64),
  routes: [],
  changes: [],
  changes_total: 0,
  eligible_target_keys: ["unified-uat"],
  active_target_keys: [],
  stale_activation: false,
};

describe("project activation API client", () => {
  it("reads the preview and posts activation only under the project slug path", async () => {
    await getActivationPreview("acme-a");
    await activateTargets("acme-a", { preview_digest: "a".repeat(64), target_keys: ["unified-uat"] });
    expect(apiGet).toHaveBeenCalledWith("/api/v1/projects/acme-a/activation/preview");
    expect(apiPost).toHaveBeenCalledWith("/api/v1/projects/acme-a/activation", {
      preview_digest: "a".repeat(64),
      target_keys: ["unified-uat"],
    });
  });
});

describe("canActivateKeys", () => {
  it("allows only a non-empty selection of routable targets", () => {
    expect(canActivateKeys(["unified-uat"], ["unified-uat"])).toBe(true);
    expect(canActivateKeys(["unified-uat"], [])).toBe(false);
    expect(canActivateKeys(["unified-uat"], ["unified-uat", "fixture-uat"])).toBe(false);
    expect(canActivateKeys([], ["fixture-uat"])).toBe(false);
  });
});

describe("summaries and status copy", () => {
  const route: ActivationRoute = {
    target_key: "unified-uat",
    target_label: "Unified UAT",
    environment: "uat",
    stack_source_dir: "stacks/ec2",
    state_key_ref: "state-ec2",
    repository_label: "platform-repo",
    status: "routable",
    reason: null,
  };

  it("names the stack and the repository for a route, and says when none is mapped", () => {
    expect(routeSummary(route)).toBe("stacks/ec2, repository platform-repo");
    expect(routeSummary({ ...route, stack_source_dir: null, repository_label: null })).toBe("No stack mapped");
    expect(changeSummary({ code: "req-1", state: "Pending", target_key: "unified-uat", stack_source_dir: null, status: "blocked", reason: null })).toBe(
      "No stack selected",
    );
  });

  it("explains the activation state in plain words", () => {
    expect(activationStatusText(preview)).toBe("Not activated. Select routable targets below after you have reviewed the routing.");
    expect(activationStatusText({ ...preview, active_target_keys: ["unified-uat"] })).toBe(
      "Activated under this routing: unified-uat.",
    );
    expect(activationStatusText({ ...preview, stale_activation: true })).toContain("changed since the last activation");
  });

  it("uses fixed refusal copy and never a raw reason", () => {
    expect(refusalText("stale_preview")).toContain("Review the preview again");
    expect(refusalText("not_eligible")).toContain("not routable");
    expect(refusalText("unknown_target")).toContain("not in this project");
    expect(refusalText(undefined)).toBe("The activation could not be saved. Try again in a moment.");
  });
});
