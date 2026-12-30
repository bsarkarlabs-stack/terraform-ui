#!/usr/bin/env python3
"""Rewrite the Status and Evidence columns of docs/TRACEABILITY.md from docs/verdicts.tsv.

verdicts.tsv: case<TAB>PASS|FAIL<TAB>revision<TAB>verifier<TAB>note. The last line per case wins.
Only a PASS on a revision that `git merge-base --is-ancestor` finds in HEAD counts as accepted;
a PASS on anything else (working tree, frozen candidate) is provisional.
"""

import pathlib
import subprocess

root = pathlib.Path(__file__).resolve().parent.parent
verdicts = {}
for line in (root / "docs/verdicts.tsv").read_text(encoding="utf-8").splitlines():
    if line.strip() and not line.startswith("#"):
        case, result, revision, verifier, note = line.split("\t")
        verdicts[case] = (result, revision, verifier, note)


def committed(revision):
    return subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", revision, "HEAD"],
        capture_output=True,
    ).returncode == 0


table = root / "docs/TRACEABILITY.md"
out, counts = [], {}
for line in table.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.split("|")[1:-1]] if line.startswith("|") else []
    case = cells[5].split(":")[0] if len(cells) == 9 else ""
    if case in verdicts:
        result, revision, verifier, note = verdicts[case]
        if result == "FAIL":
            cells[6] = "failed verification"
        else:
            cells[6] = "accepted" if committed(revision) else "provisional pass"
        cells[7] = f"{result} {revision[:8]} {verifier}: {note}"
        line = "| " + " | ".join(cells) + " |"
        counts[cells[6]] = counts.get(cells[6], 0) + 1
    out.append(line)
table.write_text("\n".join(out) + "\n", encoding="utf-8")
print(counts)
