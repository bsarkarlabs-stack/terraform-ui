"""Command-line simulated agent (TEST CLIENT, not Cursor). Used by the browser specs to act on the Cursor side.

    python -m tests.e2e.simulated_agent claim <code>         # claim a Pending request over MCP, print JSON
    python -m tests.e2e.simulated_agent submit-diff <code>   # claim, edit the workspace, submit the diff, print JSON
    python -m tests.e2e.simulated_agent create <summary> <idempotency-key>
                                                             # create a request from the Cursor side, print JSON
    python -m tests.e2e.simulated_agent fail <code>         # claim, print JSON, wait for one stdin line, mark Failed

Every line it prints on stdout is JSON. The agent is labelled "simulated agent (test client)" in the UI, and it
never talks to a real Cursor IDE, AWS or GitHub.

create: the configuration is derived from the idempotency key, so a second call with the same key and summary sends the
same input and gets the same request back. Exit codes: 0 created or replayed, 1 refused or not reachable, 2 bad
arguments. A failure writes one line to stderr, never the MCP token or the session credential.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys

from tests.e2e.client import McpToolError, SimulatedAgent, mcp_token

USAGE = (
    "usage: simulated_agent (claim|submit-diff|fail) <request-code>\n"
    "       simulated_agent create <summary> <idempotency-key>\n"
)
IDEMPOTENCY_KEY = re.compile(r"[A-Za-z0-9._:-]{8,128}")  # the same rule as the MCP tool
MAX_MESSAGE = 300


def configuration_for(idempotency_key: str) -> dict[str, str]:
    """A valid aws_subnet configuration that depends only on the key (the same mock VPC as subnet_configuration)."""
    digest = hashlib.sha256(idempotency_key.encode()).hexdigest()
    n = int(digest, 16)
    return {
        "vpc_id": "vpc-mock-01",
        "subnet_name": f"e2e-cursor-{digest[:10]}",  # 10 characters: never a 12-digit account id
        "cidr_block": f"10.10.{n % 250 + 3}.{n // 250 % 16 * 16}/28",
        "availability_zone": "mock-az-a",
        "route_table_id": "rtb-mock-private",
    }


def safe_message(exc: Exception, agent: SimulatedAgent) -> str:
    """One line for stderr. Only a tool refusal shows its text; any other error shows its type alone."""
    if not isinstance(exc, McpToolError):
        return f"the MCP call failed ({type(exc).__name__})"
    text = " ".join(str(exc).split())
    for secret in (mcp_token(), agent.credential):
        if secret:
            text = text.replace(secret, "[redacted]")
    return f"refused: {text[:MAX_MESSAGE]}"


def create(summary: str, idempotency_key: str) -> int:
    if not summary.strip() or IDEMPOTENCY_KEY.fullmatch(idempotency_key) is None:
        sys.stderr.write("create needs a summary and a key of 8 to 128 letters, digits, dots, colons, - or _\n")
        return 2
    agent = SimulatedAgent()
    try:
        created = agent.create_from_cursor(
            summary=summary, idempotency_key=idempotency_key, configuration=configuration_for(idempotency_key)
        )
        line = json.dumps({"code": created["code"], "state": created["state"], "origin": created["origin"]})
    except Exception as exc:  # the caller gets an exit code and a safe line, never a traceback
        sys.stderr.write(f"create failed: {safe_message(exc, agent)}\n")
        return 1
    print(line)
    return 0


def fail(code: str) -> int:
    """Claim the request, report it, then mark it Failed with update_request_status after one line on stdin.

    The claim stays open while the caller reads the printed line, so a browser check can see the held lease first.
    """
    if not code.strip() or any(ch.isspace() for ch in code):
        sys.stderr.write("fail needs one request code\n")
        return 2
    agent = SimulatedAgent()
    try:
        claimed = agent.claim(code)
    except Exception as exc:  # the caller gets an exit code and a safe line, never a traceback
        sys.stderr.write(f"fail failed: {safe_message(exc, agent)}\n")
        return 1
    print(json.dumps({"code": code, "state": claimed["state"]}), flush=True)
    if sys.stdin.readline() == "":
        sys.stderr.write("fail failed: stdin closed before the go-ahead line\n")
        return 1
    try:
        agent.fail(code)
    except Exception as exc:
        sys.stderr.write(f"fail failed: {safe_message(exc, agent)}\n")
        return 1
    return 0


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[0] == "create":
        return create(argv[1], argv[2])
    if len(argv) == 2 and argv[0] == "fail":
        return fail(argv[1])
    if argv[:1] == ["fail"]:
        sys.stderr.write("fail needs one request code\n")
        return 2
    if len(argv) != 2 or argv[0] not in {"claim", "submit-diff"}:
        sys.stderr.write(USAGE)
        return 2
    command, code = argv
    agent = SimulatedAgent()
    claimed = agent.claim(code)
    if command == "claim":
        print(json.dumps({"code": code, "state": claimed["state"], "workspace": claimed["workspace"]}))
        return 0
    agent.progress(code, "Editing the workspace (simulated agent)", 50)
    agent.edit_marker(code)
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
