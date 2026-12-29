import { describe, expect, it } from "vitest";
import { parseUnifiedDiff } from "./diff";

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
