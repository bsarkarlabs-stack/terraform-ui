"""Settings for the MCP server and its queue, read from the environment (12-factor).

Nothing secret is in the code or in a committed file. Local values go in `.env` (git-ignored),
and the Cursor side reads SBE_MCP_TOKEN from the Windows user environment.

| Variable               | Meaning                                              | Default                      |
|------------------------|------------------------------------------------------|------------------------------|
| SBE_MCP_TOKEN          | Bearer token for /mcp/. Unset means every call is 401 | unset (fail closed)          |
| SBE_MCP_PROJECTS       | Comma-separated project ids this agent may act for    | empty (nothing is visible)   |
| SBE_WORK_DIR           | Folder for disposable clones and diffs               | ~/.sbe-platform/work         |
| SBE_SOURCE_REPO        | Absolute local path of the Terraform source (D.1: no URL) | unset (claim is refused) |
| SBE_LEASE_MINUTES      | Lease length, 1 to 240                               | 15                           |
| SBE_LEASE_MAX_HOURS    | Longest total lease, renewals included, 1 to 24      | 2                            |
| SBE_AGENT_SESSION_HOURS| Agent session credential lifetime, 1 to 72           | 12                           |
| SBE_SEED_DEMO          | "1" loads the MOCK demo requests (test loop only)    | off                          |
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path


def _bounded_int(env: os._Environ[str], name: str, default: int, low: int, high: int) -> int:
    value = int(env.get(name, str(default)))
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return value


@dataclass(frozen=True)
class McpSettings:
    token: str | None
    projects: frozenset[str]
    work_dir: Path
    source_repo: str | None
    lease_ttl: timedelta
    seed_demo: bool
    # Defaults keep existing direct constructions (tests, tools) valid; from_env reads the real values.
    lease_max: timedelta = timedelta(hours=2)
    session_ttl: timedelta = timedelta(hours=12)

    @classmethod
    def from_env(cls) -> McpSettings:
        env = os.environ
        projects = frozenset(p.strip() for p in env.get("SBE_MCP_PROJECTS", "").split(",") if p.strip())
        minutes = _bounded_int(env, "SBE_LEASE_MINUTES", 15, 1, 240)
        max_hours = _bounded_int(env, "SBE_LEASE_MAX_HOURS", 2, 1, 24)
        session_hours = _bounded_int(env, "SBE_AGENT_SESSION_HOURS", 12, 1, 72)
        work = env.get("SBE_WORK_DIR") or str(Path.home() / ".sbe-platform" / "work")
        return cls(
            token=env.get("SBE_MCP_TOKEN") or None,
            projects=projects,
            work_dir=Path(work),
            source_repo=env.get("SBE_SOURCE_REPO") or None,
            lease_ttl=timedelta(minutes=minutes),
            seed_demo=env.get("SBE_SEED_DEMO", "") == "1",
            lease_max=timedelta(hours=max_hours),
            session_ttl=timedelta(hours=session_hours),
        )
