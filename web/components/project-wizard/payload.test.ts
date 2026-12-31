import { describe, expect, it } from "vitest";
import { normalisePayload, parseList, withCustomTags, withSection, withTag } from "./payload";

describe("parseList", () => {
  it("splits on commas and newlines and drops empty items", () => {
    expect(parseList("dev, uat\n\n staging ,")).toEqual(["dev", "uat", "staging"]);
  });

  it("returns nothing for an empty answer", () => {
    expect(parseList("   ")).toEqual([]);
  });
});

describe("withTag", () => {
  it("sets one tag and keeps the other tags", () => {
    const first = withTag({}, "Owner", "platform-team");
    const second = withTag(first, "Environment", "dev");
    expect(second.project?.tags).toEqual({ Owner: "platform-team", Environment: "dev" });
  });

  it("keeps an empty value, so the API reports it as missing", () => {
    expect(withTag({}, "CostCenter", "").project?.tags).toEqual({ CostCenter: "" });
  });
});

describe("withCustomTags and withSection", () => {
  it("replaces the custom tag list without touching the mandatory tags", () => {
    const base = withTag({}, "Owner", "platform-team");
    const next = withCustomTags(base, [{ key: "Team", value: "sre" }]);
    expect(next.project?.custom_tags).toEqual([{ key: "Team", value: "sre" }]);
    expect(next.project?.tags).toEqual({ Owner: "platform-team" });
  });

  it("merges values into one section", () => {
    const next = withSection({ cloud: { account_label: "Sandbox" } }, "cloud", { region: "us-east-1" });
    expect(next.cloud).toEqual({ account_label: "Sandbox", region: "us-east-1" });
  });
});

describe("normalisePayload", () => {
  it("fills every section the API reads and drops keys the form does not own", () => {
    const out = normalisePayload({ legacy: 1 } as never);
    expect(out.terraform?.directory).toBe(".");
    expect(out.automation?.approval_required).toBe(true);
    expect(out.cursor?.enable_mcp).toBe(false);
    expect(out).not.toHaveProperty("legacy");
  });
});
