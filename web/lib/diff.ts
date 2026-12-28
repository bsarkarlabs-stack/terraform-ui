// Diff helpers. The diff viewer shows a unified diff that the Cursor Agent submitted (C5-1). It never applies a patch.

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
