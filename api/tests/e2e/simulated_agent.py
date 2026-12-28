"""Command-line simulated agent (TEST CLIENT, not Cursor). Used by the browser specs to act on the Cursor side.

    python -m tests.e2e.simulated_agent claim <code>         # claim a Pending request over MCP, print JSON
    python -m tests.e2e.simulated_agent submit-diff <code>   # claim, edit the workspace, submit the diff, print JSON

Every line it prints is JSON on stdout. The agent is labelled "simulated agent (test client)" in the UI, and it
never talks to a real Cursor IDE, AWS or GitHub.
"""

from __future__ import annotations

import json
import sys

from tests.e2e.client import SimulatedAgent, marker_files


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in {"claim", "submit-diff"}:
        sys.stderr.write("usage: simulated_agent (claim|submit-diff) <request-code>\n")
        return 2
    command, code = argv
    agent = SimulatedAgent()
    claimed = agent.claim(code)
    if command == "claim":
        print(json.dumps({"code": code, "state": claimed["state"], "workspace": claimed["workspace"]}))
        return 0
    agent.progress(code, "Editing the workspace (simulated agent)", 50)
    agent.edit_workspace(code, marker_files(code))
    submitted = agent.submit_diff(code)
    print(
        json.dumps(
            {
                "code": code,
                "state": submitted["state"],
                "changed_files": submitted["changed_files"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
