import { describe, expect, it } from "vitest";
import { buildMockDiff, parseUnifiedDiff } from "./diff";
import { requests } from "./mock-data";

describe("parseUnifiedDiff", () => {
  it("marks additions, removals, headers and context", () => {
    const lines = parseUnifiedDiff("--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n same");
    expect(lines.map((l) => l.kind)).toEqual(["header", "header", "header", "del", "add", "context"]);
  });

  it("does not treat +++ or --- headers as changes", () => {
    const [first, second] = parseUnifiedDiff("--- /dev/null\n+++ b/file.tfvars");
    expect(first.kind).toBe("header");
    expect(second.kind).toBe("header");
  });
});

describe("buildMockDiff", () => {
  it("has no diff before the code step", () => {
    const pending = requests.find((r) => r.id === "req-0001");
    expect(pending && buildMockDiff(pending, "mock-region")).toBeNull();
  });

  it("adds every tfvars line for a completed request", () => {
    const done = requests.find((r) => r.id === "req-0003");
    const diff = done ? buildMockDiff(done, "mock-region") : null;
    expect(diff).not.toBeNull();
    const added = parseUnifiedDiff(diff ?? "").filter((l) => l.kind === "add");
    expect(added.length).toBeGreaterThan(0);
    expect(added.some((l) => l.text.includes("10.10.4.0/24"))).toBe(true);
  });
});
