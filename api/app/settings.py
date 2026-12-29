"""Settings for the MCP server and its queue, read from the environment (12-factor).

Nothing secret is in the code or in a committed file. Local values go in `.env` (git-ignored),
and the Cursor side reads SBE_MCP_TOKEN from the Windows user environment.

| Variable            | Meaning                                              | Default                      |
|---------------------|------------------------------------------------------|------------------------------|
| SBE_MCP_TOKEN       | Bearer token for /mcp/. Unset means every call is 401 | unset (fail closed)          |
| SBE_MCP_PROJECTS    | Comma-separated project ids this agent may act for    | empty (nothing is visible)   |
| SBE_WORK_DIR        | Folder for disposable clones and diffs               | ~/.sbe-platform/work         |
| SBE_SOURCE_REPO     | Absolute local path of the Terraform source (D.1: no URL) | unset (claim is refused) |
| SBE_LEASE_MINUTES   | Lease length, 1 to 240                               | 15                           |
| SBE_SEED_DEMO       | "1" loads the MOCK demo requests (test loop only)    | off                          |
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path


def _token(raw: str | None) -> str | None:
    """SBE_MCP_TOKEN with surrounding whitespace removed. An empty or whitespace-only value is no token at all,
    so the endpoint fails closed (every call is 401) instead of accepting a blank bearer value."""
    token = (raw or "").strip()
    return token or None


@dataclass(frozen=True)
class McpSettings:
    token: str | None
    projects: frozenset[str]
    work_dir: Path
    source_repo: str | None
    lease_ttl: timedelta
    seed_demo: bool

    @classmethod
    def from_env(cls) -> McpSettings:
        env = os.environ
        projects = frozenset(p.strip() for p in env.get("SBE_MCP_PROJECTS", "").split(",") if p.strip())
        minutes = int(env.get("SBE_LEASE_MINUTES", "15"))
        if not 1 <= minutes <= 240:
            raise ValueError("SBE_LEASE_MINUTES must be between 1 and 240.")
        work = env.get("SBE_WORK_DIR") or str(Path.home() / ".sbe-platform" / "work")
        return cls(
            token=_token(env.get("SBE_MCP_TOKEN")),
            projects=projects,
            work_dir=Path(work),
            source_repo=env.get("SBE_SOURCE_REPO") or None,
            lease_ttl=timedelta(minutes=minutes),
            seed_demo=env.get("SBE_SEED_DEMO", "") == "1",
        )
