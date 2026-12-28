import { parseUnifiedDiff } from "@/lib/diff";

// Renders a unified diff with one row per line. Additions and removals get a colour and a text marker, so the
// meaning does not depend on colour alone.
export function DiffView({ patch, label }: { patch: string; label: string }) {
  const lines = parseUnifiedDiff(patch);
  return (
    <div className="diff" role="region" aria-label={label} tabIndex={0}>
      {lines.map((line, index) => (
        <span key={index} className={`diff-line ${line.kind}`}>
          {line.kind === "add" ? "+ " : line.kind === "del" ? "- " : "  "}
          {line.kind === "add" || line.kind === "del" ? line.text.slice(1) : line.text}
        </span>
      ))}
    </div>
  );
}
