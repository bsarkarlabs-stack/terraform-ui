#!/usr/bin/env python3
"""Create the installation's .env and give it its own MCP bearer token (per installation, never the example value).

Usage: python scripts/init_env.py [path-to-env-file]   (default: .env next to this repository)

- Creates the file from .env.example when it does not exist.
- Writes a fresh random SBE_MCP_TOKEN only when the line is missing, empty or still the example placeholder.
  An existing real token is never replaced, so re-running the script is safe.
- Never prints the token. It reports only what it did. Every other line is kept byte for byte.
"""

from __future__ import annotations

import pathlib
import re
import secrets
import sys

PLACEHOLDER = "change-me-local-only"
TOKEN_LINE = re.compile(r"^SBE_MCP_TOKEN=(.*?)\r?$")


def init_env(env_path: pathlib.Path, example_path: pathlib.Path) -> str:
    if not env_path.exists():
        env_path.write_bytes(example_path.read_bytes())
        created = True
    else:
        created = False
    text = env_path.read_bytes().decode("utf-8")
    lines = text.splitlines(keepends=True)
    index = next((i for i, line in enumerate(lines) if TOKEN_LINE.match(line)), None)
    current = TOKEN_LINE.match(lines[index]).group(1).strip() if index is not None else ""
    if current and current != PLACEHOLDER:
        return "kept" if not created else "created"
    token = f"{secrets.token_hex(32)}"
    if index is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        lines.append(f"SBE_MCP_TOKEN={token}\n")
    else:
        ending = "\r\n" if lines[index].endswith("\r\n") else "\n"
        lines[index] = f"SBE_MCP_TOKEN={token}{ending}"
    env_path.write_bytes("".join(lines).encode("utf-8"))
    return "generated"


def main(argv: list[str]) -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    env_path = pathlib.Path(argv[1]) if len(argv) > 1 else root / ".env"
    example_path = root / ".env.example"
    outcome = init_env(env_path, example_path)
    messages = {
        "generated": "SBE_MCP_TOKEN was generated for this installation. The value is not printed.",
        "kept": "SBE_MCP_TOKEN is already set; it was left unchanged.",
        "created": "The .env file was created and SBE_MCP_TOKEN was generated. The value is not printed.",
    }
    print(messages[outcome])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
