"""Source binding for a protected run (G01, master §8 and §17.15).

The workflow ref (the branch of the workflow repository that holds the protected workflow) and the exact
source commit (the 40-hex Terraform source revision) are two separate controls. Neither may stand in for the
other. The binding is checked against the expected project values before any simulated init.

Error messages carry a fixed reason only. They never echo a submitted value.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
# A branch or tag name. It must not look like a commit id and must not contain traversal or option-like text.
REF_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
ACCOUNT_ID = re.compile(r"^[0-9]{12}$")

# Fixed refusal reasons. The order is the order in which checks run.
REASONS = ("source_sha", "workflow_ref", "branch", "tenant", "account", "role", "backend")


class SourceBindingError(Exception):
    """The binding does not match the expected project values. `reason` is one of REASONS."""

    def __init__(self, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError("unknown refusal reason")
        super().__init__(f"source binding refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class SourceBinding:
    """What a protected run is bound to. Every field is checked before simulated init."""

    tenant_id: str
    account_id: str
    role_ref: str
    backend: str
    branch: str
    source_sha: str
    workflow_ref: str


@dataclass(frozen=True)
class Expectation:
    """The project's registered values. A binding must match all of them."""

    tenant_id: str
    account_id: str
    role_ref: str
    backend: str
    branch: str
    workflow_ref: str


def is_full_sha(value: str) -> bool:
    return FULL_SHA.fullmatch(value) is not None


def is_ref_name(value: str) -> bool:
    """A ref name is a branch or tag name. A 40-hex value is refused so a commit id cannot pose as a ref."""
    if ".." in value or value.endswith(("/", ".")) or is_full_sha(value):
        return False
    return REF_NAME.fullmatch(value) is not None


def check_binding(binding: SourceBinding, expected: Expectation) -> None:
    """Raise SourceBindingError for the first failed check. Pure: no I/O, no adapter call."""
    if not is_full_sha(binding.source_sha):
        raise SourceBindingError("source_sha")
    if not is_ref_name(binding.workflow_ref) or binding.workflow_ref == binding.source_sha:
        raise SourceBindingError("workflow_ref")
    if binding.workflow_ref != expected.workflow_ref:
        raise SourceBindingError("workflow_ref")
    if binding.branch != expected.branch:
        raise SourceBindingError("branch")
    if binding.tenant_id != expected.tenant_id:
        raise SourceBindingError("tenant")
    if not ACCOUNT_ID.fullmatch(binding.account_id) or binding.account_id != expected.account_id:
        raise SourceBindingError("account")
    if binding.role_ref != expected.role_ref:
        raise SourceBindingError("role")
    if binding.backend != expected.backend:
        raise SourceBindingError("backend")


def simulated_init[T](binding: SourceBinding, expected: Expectation, init: Callable[[SourceBinding], T]) -> T:
    """Run the simulated init only after every binding check passes. A refusal never calls `init`."""
    check_binding(binding, expected)
    return init(binding)


def source_head_sha(repo: Path, *, timeout_seconds: float = 20.0) -> str:
    """Exact HEAD commit of a local source repository. Read only: no fetch, no push, no hooks."""
    try:
        # Fixed argv, no shell, read-only git command. `git` is resolved from PATH on purpose.
        completed = subprocess.run(  # noqa: S603
            ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SourceBindingError("source_sha") from error
    sha = completed.stdout.strip()
    if completed.returncode != 0 or not is_full_sha(sha):
        raise SourceBindingError("source_sha")
    return sha
