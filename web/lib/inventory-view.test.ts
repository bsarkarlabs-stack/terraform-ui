import { describe, expect, it } from "vitest";
import type { DiscoveryRun, InventoryItem } from "./api/inventory";
import {
  DEPLOYMENT_LABELS,
  OWNERSHIP_LABELS,
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPES,
  displayState,
  inventoryQuery,
  isUnverified,
  labelOf,
  parseInventoryFilters,
  stateTone,
  targetDiscovery,
  verifiedItem,
} from "./inventory-view";

function item(overrides: Partial<InventoryItem> = {}): InventoryItem {
  return {
    id: "00000000-0000-0000-0000-000000000001",
    target: "unified-uat",
    account_ref: "acct-ref",
    region: "mock-region",
    stack: null,
    terraform_address: null,
    resource_type: "subnet",
    identifier: "subnet-1",
    name: "app",
    source_status: "ok",
    deployment_status: "deployed",
    ownership_status: "managed",
    attributes: {},
    observed_run_id: "00000000-0000-0000-0000-000000000002",
    observed_at: "2026-12-29T10:00:00+00:00",
    ...overrides,
  };
}

function run(overrides: Partial<DiscoveryRun> = {}): DiscoveryRun {
  return {
    id: "run-1",
    kind: "aws",
    target: "unified-uat",
    status: "succeeded",
    error_code: null,
    item_count: 0,
    started_at: "2026-12-29T10:00:00+00:00",
    finished_at: "2026-12-29T10:01:00+00:00",
    ...overrides,
  };
}

describe("inventory filters", () => {
  it("keeps only known values and drops anything else", () => {
    const filters = parseInventoryFilters({
      target: "unified-uat",
      resource_type: "subnet",
      source_status: "ok",
      deployment_status: "not_deployed",
      ownership_status: "managed",
    });
    expect(filters).toEqual({
      target: "unified-uat",
      resourceType: "subnet",
      sourceStatus: "ok",
      deploymentStatus: "not_deployed",
      ownershipStatus: "managed",
    });
  });

  it("refuses unknown resource types, statuses and malformed target keys", () => {
    const filters = parseInventoryFilters({
      target: "bad target!",
      resource_type: "aws_s3_bucket",
      source_status: "deployed",
      deployment_status: "ok",
      ownership_status: "",
    });
    expect(filters).toEqual({
      target: "",
      resourceType: "",
      sourceStatus: "",
      deploymentStatus: "",
      ownershipStatus: "",
    });
  });

  it("builds the API query without empty filters", () => {
    const query = inventoryQuery(
      parseInventoryFilters({ target: "unified-uat", deployment_status: "deployed" }),
    );
    expect(query).toEqual({
      target: "unified-uat",
      resource_type: "",
      source_status: "",
      deployment_status: "deployed",
      ownership_status: "",
    });
  });
});

describe("the unverified label", () => {
  it("marks not_verified and unknown on deployment or ownership", () => {
    expect(isUnverified({ deployment_status: "not_verified", ownership_status: "managed" })).toBe(true);
    expect(isUnverified({ deployment_status: "deployed", ownership_status: "unknown" })).toBe(true);
    expect(isUnverified({ deployment_status: "unknown", ownership_status: "managed" })).toBe(true);
  });

  it("does not mark verified or plainly absent items", () => {
    expect(isUnverified({ deployment_status: "deployed", ownership_status: "managed" })).toBe(false);
    expect(isUnverified({ deployment_status: "not_deployed", ownership_status: "managed" })).toBe(false);
  });

  it("shows Unverified as the display state for an unverified item", () => {
    const state = displayState(item({ deployment_status: "not_verified", ownership_status: "not_verified" }));
    expect(state).toBe("Unverified");
    expect(stateTone(state)).toBe("attention");
  });
});

describe("display state from the three fields", () => {
  it("maps each combination to one label", () => {
    expect(displayState(item())).toBe("Deployed");
    expect(displayState(item({ deployment_status: "not_deployed" }))).toBe("Not deployed");
    expect(displayState(item({ deployment_status: "deployed", ownership_status: "unmanaged" }))).toBe("Unmanaged");
    expect(displayState(item({ deployment_status: "unknown", ownership_status: "managed" }))).toBe("Unverified");
    expect(displayState(item({ source_status: "pending", deployment_status: "pending", ownership_status: "pending" }))).toBe(
      "Pending",
    );
  });

  it("uses the tone for each display state", () => {
    expect(stateTone("Deployed")).toBe("good");
    expect(stateTone("Not deployed")).toBe("bad");
    expect(stateTone("Pending")).toBe("working");
    expect(stateTone("Terraform-defined")).toBe("neutral");
  });
});

describe("the pending panel rule", () => {
  it("stays while no run has succeeded for the target, and says why", () => {
    expect(targetDiscovery("unified-uat", []).succeeded).toBe(false);
    expect(targetDiscovery("unified-uat", []).reason).toBe("No discovery run has been started for this target yet.");
  });

  it("gives the true reason for the latest failed or partial run", () => {
    const result = targetDiscovery("unified-uat", [
      run({ status: "partial", error_code: "e2e_fixture", started_at: "2026-12-29T10:00:00+00:00" }),
      run({ status: "failed", error_code: "access_denied", started_at: "2026-12-29T11:00:00+00:00" }),
    ]);
    expect(result.succeeded).toBe(false);
    expect(result.reason).toBe("The last run ended as failed (access_denied). No run has succeeded for this target yet.");
  });

  it("reports a running run as running, not as failed", () => {
    const result = targetDiscovery("unified-uat", [run({ status: "running" })]);
    expect(result.succeeded).toBe(false);
    expect(result.reason).toContain("still running");
  });

  it("is removed once a succeeded run exists for that target only", () => {
    expect(targetDiscovery("unified-uat", [run()])).toEqual({ succeeded: true, reason: "" });
    expect(targetDiscovery("other-target", [run()]).succeeded).toBe(false);
  });
});

describe("DEF-10: Deployed and Managed need verified identity evidence", () => {
  const LINKED = { stack: "network", terraform_address: "aws_subnet.app" } as const;
  const DEPLOYMENTS = ["deployed", "not_deployed", "unknown", "not_verified", "pending"] as const;
  const OWNERSHIPS = ["managed", "unmanaged", "unknown", "not_verified", "pending"] as const;
  const SOURCES = ["ok", "partial"] as const;
  const LINKS = [
    { stack: "network", terraform_address: "aws_subnet.app" },
    { stack: null, terraform_address: null },
  ] as const;
  // "none" means no run exists for the target; "other" is a succeeded run for another target only.
  const RUN_CASES = ["none", "other", "running", "failed", "partial", "succeeded"] as const;

  function runsFor(kind: (typeof RUN_CASES)[number]): DiscoveryRun[] {
    if (kind === "none") return [];
    if (kind === "other") return [run({ target: "other-target", status: "succeeded" })];
    return [run({ status: kind })];
  }

  it("shows Deployed only for a stored deployed status with a succeeded run for its target", () => {
    const verified = verifiedItem(item({ ...LINKED, deployment_status: "deployed" }), runsFor("succeeded"));
    expect(verified.deployment_status).toBe("deployed");
    expect(verified.ownership_status).toBe("managed");
    expect(displayState(verified)).toBe("Deployed");
  });

  it("shows Deployment not verified for a stored deployed status with no succeeded run", () => {
    for (const kind of ["none", "other", "running", "failed", "partial"] as const) {
      const verified = verifiedItem(item({ deployment_status: "deployed" }), runsFor(kind));
      expect(verified.deployment_status, kind).toBe("not_verified");
      expect(labelOf(DEPLOYMENT_LABELS, verified.deployment_status), kind).toBe("Deployment not verified");
      expect(displayState(verified), kind).not.toBe("Deployed");
    }
  });

  it("never shows Managed by Terraform for an AWS-only item, even with a succeeded run", () => {
    const awsOnly = item({ stack: null, terraform_address: null, deployment_status: "deployed" });
    const verified = verifiedItem(awsOnly, runsFor("succeeded"));
    expect(verified.ownership_status).toBe("not_verified");
    expect(labelOf(OWNERSHIP_LABELS, verified.ownership_status)).toBe("Ownership not verified");
    expect(displayState(verified)).toBe("Unverified");
  });

  it("keeps Managed only for a Git-defined item with a complete source scan", () => {
    expect(verifiedItem(item(LINKED), runsFor("succeeded")).ownership_status).toBe("managed");
    // Managed is the Terraform identity: the AWS run does not decide it.
    expect(verifiedItem(item(LINKED), runsFor("partial")).ownership_status).toBe("managed");
    expect(verifiedItem(item({ ...LINKED, source_status: "partial" }), runsFor("succeeded")).ownership_status).toBe("not_verified");
    expect(verifiedItem(item({ ...LINKED, terraform_address: null }), runsFor("succeeded")).ownership_status).toBe("not_verified");
  });

  it("covers every combination of stored statuses, linkage and run status, and only lowers a status", () => {
    let cases = 0;
    for (const deployment of DEPLOYMENTS)
      for (const ownership of OWNERSHIPS)
        for (const source of SOURCES)
          for (const link of LINKS)
            for (const kind of RUN_CASES) {
              const stored = item({ deployment_status: deployment, ownership_status: ownership, source_status: source, ...link });
              const runs = runsFor(kind);
              const succeeded = kind === "succeeded";
              const verified = verifiedItem(stored, runs);
              cases += 1;

              expect(["deployed", "not_deployed", "unknown", "not_verified", "pending"]).toContain(verified.deployment_status);
              if (verified.deployment_status === "deployed") expect(deployment === "deployed" && succeeded).toBe(true);
              if (verified.deployment_status !== deployment) {
                expect(verified.deployment_status).toBe("not_verified");
                expect(deployment === "deployed" || deployment === "not_deployed").toBe(true);
                expect(succeeded).toBe(false);
              }
              if (verified.ownership_status === "managed") {
                expect(ownership === "managed" && source === "ok" && link.stack !== null).toBe(true);
              }
              if (ownership === "managed" && verified.ownership_status !== "managed") {
                expect(verified.ownership_status).toBe("not_verified");
              }
              if (ownership !== "managed") expect(verified.ownership_status).toBe(ownership);
              // Any Deployed or Managed label on the page is backed by verified evidence.
              if (displayState(verified) === "Deployed") expect(succeeded).toBe(true);
            }
    expect(cases).toBe(DEPLOYMENTS.length * OWNERSHIPS.length * SOURCES.length * LINKS.length * RUN_CASES.length);
  });

  it("does not change the stored item it was given", () => {
    const stored = item({ deployment_status: "deployed" });
    verifiedItem(stored, runsFor("partial"));
    expect(stored.deployment_status).toBe("deployed");
  });
});

describe("resource type labels", () => {
  it("labels key_pair and instance_type so the table does not show the raw type", () => {
    expect(labelOf(RESOURCE_TYPE_LABELS, "key_pair")).toBe("Key pair");
    expect(labelOf(RESOURCE_TYPE_LABELS, "instance_type")).toBe("Instance type");
  });

  it("labels every resource type in the filter list", () => {
    for (const type of RESOURCE_TYPES) {
      expect(RESOURCE_TYPE_LABELS[type], type).toBeDefined();
    }
  });

  it("keeps key_pair and instance_type out of the filter list, which matches the API enum", () => {
    expect(RESOURCE_TYPES).not.toContain("key_pair");
    expect(RESOURCE_TYPES).not.toContain("instance_type");
    expect(parseInventoryFilters({ resource_type: "key_pair" }).resourceType).toBe("");
    expect(parseInventoryFilters({ resource_type: "instance_type" }).resourceType).toBe("");
  });
});
