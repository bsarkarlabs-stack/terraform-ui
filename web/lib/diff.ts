// Diff helpers for the mock diff viewer. The viewer shows a unified diff; it never applies a patch.
import { buildSubnetTfvars } from "./subnet-hcl";
import type { MockRequest } from "./mock-data";

export type DiffLine = { kind: "add" | "del" | "context" | "header"; text: string };

// Classifies each line of a unified diff. Lines starting with "+++" or "---" are headers, not changes.
export function parseUnifiedDiff(patch: string): DiffLine[] {
  return patch.split("\n").map((text) => {
    if (text.startsWith("+++") || text.startsWith("---") || text.startsWith("@@")) {
      return { kind: "header", text };
    }
    if (text.startsWith("+")) return { kind: "add", text };
    if (text.startsWith("-")) return { kind: "del", text };
    return { kind: "context", text };
  });
}

// The subnet stack writes one tfvars file per target. Before the code step, there is no diff.
export function buildMockDiff(request: MockRequest, region: string): string | null {
  if (request.state === "Pending" || request.state === "NeedsCorrection" || request.state === "Claimed") {
    return null;
  }
  const path = `subnet/${request.targetId}.tfvars`;
  const body = buildSubnetTfvars(request.input, region)
    .split("\n")
    .map((line) => `+${line}`)
    .join("\n");
  return [`--- /dev/null`, `+++ b/${path}`, `@@ -0,0 +1 @@ new file (mock)`, body].join("\n");
}
