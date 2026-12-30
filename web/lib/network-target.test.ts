import { describe, expect, it } from "vitest";
import { pickNetworkTarget } from "./network-target";

const targets: [{ key: string }, ...{ key: string }[]] = [{ key: "sandbox" }, { key: "uat" }];
const load = async (key: string) => ({ ok: true as const, data: key === "uat" ? ["vpc-1"] : [] });

describe("pickNetworkTarget (F3)", () => {
  it("opens the first target that has a VPC", async () => {
    const picked = await pickNetworkTarget(targets, undefined, load);
    expect(picked.target.key).toBe("uat");
    expect(picked.unknownRequested).toBe(false);
  });

  it("keeps a named target without a VPC", async () => {
    expect((await pickNetworkTarget(targets, "sandbox", load)).target.key).toBe("sandbox");
  });

  it("says when the named target is unknown", async () => {
    const picked = await pickNetworkTarget(targets, "nope", load);
    expect(picked).toMatchObject({ target: { key: "uat" }, unknownRequested: true });
  });

  it("falls back to the first target when none has a VPC or the lookup fails", async () => {
    const failed = await pickNetworkTarget(targets, undefined, async () => ({ ok: false as const, kind: "unavailable" as const }));
    expect(failed.target.key).toBe("sandbox");
    expect(failed.vpcs.ok).toBe(false);
  });
});
