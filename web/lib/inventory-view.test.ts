import { describe, expect, it } from "vitest";
import type { DiscoveryRun, InventoryItem } from "./api/inventory";
import {
  RESOURCE_TYPE_LABELS,
  RESOURCE_TYPES,
  displayState,
  freshnessOf,
  inventoryQuery,
  isImportOnly,
  isItemId,
  isSharedGroup,
  isUnverified,
  labelOf,
  parseInventoryFilters,
  refreshFailure,
  safeText,
  stateTone,
  targetDiscovery,
  targetRefresh,
  utcTime,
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

  it("filters by every resource type the API enum accepts, including key_pair", () => {
    expect(RESOURCE_TYPES).toContain("key_pair");
    expect(parseInventoryFilters({ resource_type: "key_pair" }).resourceType).toBe("key_pair");
  });

  it("keeps instance_type out of the filter list, which matches the API enum", () => {
    expect(RESOURCE_TYPES).not.toContain("instance_type");
    expect(parseInventoryFilters({ resource_type: "instance_type" }).resourceType).toBe("");
  });
});

describe("refresh state, freshness and impact helpers (D04)", () => {
  it("shows a short error code only, never provider text or an account ID", () => {
    for (const error_code of ["AccessDenied on arn:aws:iam::x", `E${"1".repeat(12)}`, "x".repeat(65)]) {
      expect(targetDiscovery("unified-uat", [run({ status: "failed", error_code })]).reason).toBe(
        "The last run ended as failed. No run has succeeded for this target yet.",
      );
    }
    expect(refreshFailure("SomethingNew")).toBe("AWS could not be read completely");
    expect(refreshFailure("constructor")).toBe("AWS could not be read completely");
    expect(refreshFailure(null)).toBe("AWS could not be read completely");
  });

  it("uses the newest finished run of this target and keeps the last good time", () => {
    const good = run({ finished_at: "2026-12-29T10:00:00Z" });
    const partial = run({ status: "partial", error_code: "Timeout", finished_at: "2026-12-29T11:00:00Z" });
    const running = run({ status: "running", finished_at: null });
    const foreign = run({ target: "other", status: "failed", finished_at: "2026-12-29T12:00:00Z" });
    expect(targetRefresh("unified-uat", [good, running, foreign, partial])).toEqual({
      lastGood: "2026-12-29T10:00:00Z",
      outcome: "incomplete",
      running: true,
      problem: "AWS did not answer in time",
    });
    expect(targetRefresh("unified-uat", [foreign])).toEqual({ lastGood: null, outcome: "none", running: false, problem: null });
  });

  it("labels stale and incomplete rows, and never guesses Current", () => {
    expect(freshnessOf({ freshness: "stale", freshness_reason: "refresh_failed" }).label).toBe("Stale");
    expect(freshnessOf({ freshness: "stale", freshness_reason: "new_reason" }).note).toBe("No finished refresh confirms this item.");
    expect(freshnessOf({ freshness: "incomplete", freshness_reason: null }).label).toBe("Incomplete");
    expect(freshnessOf({}).label).toBe("Freshness unknown");
  });

  it("treats every AWS row without verified ownership as import-only", () => {
    for (const ownership_status of ["unmanaged", "unknown", "not_verified"]) {
      expect(isImportOnly({ stack: null, ownership_status }), ownership_status).toBe(true);
    }
    expect(isImportOnly({ stack: null, ownership_status: "managed" })).toBe(false);
    expect(isImportOnly({ stack: "network", ownership_status: "unknown" })).toBe(false);
  });

  it("marks a security group shared from two users on, and no other type", () => {
    const shared = (resource_type: string, used_by_count: string) => isSharedGroup(item({ resource_type, attributes: { used_by_count } }));
    expect(shared("security_group", "2")).toBe(true);
    expect(shared("security_group", "1")).toBe(false);
    expect(shared("subnet", "2")).toBe(false);
  });

  it("hides ARN and account-shaped text and refuses a malformed item id", () => {
    expect(safeText(`acct ${"1".repeat(12)}`)).toBe("Hidden");
    expect(safeText("ARN:aws:x")).toBe("Hidden");
    expect(safeText("web-20261230")).toBe("web-20261230");
    expect(isItemId("00000000-0000-0000-0000-000000000001")).toBe(true);
    expect(isItemId("../runs")).toBe(false);
  });
});

describe("utcTime (D04 provenance)", () => {
  it("converts an offset time to UTC and names the zone", () => {
    expect(utcTime("2026-12-30T11:00:00+02:00")).toBe("2026-12-30 09:00 UTC");
    expect(utcTime("2026-12-30T09:00:00Z")).toBe("2026-12-30 09:00 UTC");
  });

  it("shows an unknown time as unknown, never as a guess", () => {
    expect(utcTime("")).toBe("Unknown time");
    expect(utcTime("not a time")).toBe("Unknown time");
  });

  it("accepts only ISO-8601 with an explicit offset, so no engine-dependent parse is used", () => {
    for (const value of [
      "2026-12-30 09:00:00+02:00", // space separator
      "2026-12-30T09:00:00", // no offset: local time, not known
      "Wed, 30 Dec 2026 09:00:00 GMT", // RFC 2822 text that Date.parse may accept
      "12/30/2026 09:00",
      "2026-12-30T09:00:00+0200", // offset without colon
      "2026-13-30T09:00:00Z", // month out of range
      "2026-02-30T09:00:00Z", // day that does not exist
      "2026-12-30T24:00:00Z", // hour out of range
    ]) {
      expect(utcTime(value), value).toBe("Unknown time");
    }
  });

  it("keeps fractional seconds (as Postgres sends them) and the Z suffix, and converts a negative offset", () => {
    expect(utcTime("2026-12-30T09:00:00.123456Z")).toBe("2026-12-30 09:00 UTC");
    expect(utcTime("2026-12-30T09:00:00.123456+00:00")).toBe("2026-12-30 09:00 UTC");
    expect(utcTime("2026-12-30T04:30:00-04:30")).toBe("2026-12-30 09:00 UTC");
    expect(utcTime("2026-12-31T00:30:00+01:00")).toBe("2026-12-30 23:30 UTC");
  });
});
