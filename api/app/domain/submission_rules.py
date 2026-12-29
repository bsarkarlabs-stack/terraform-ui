"""Minimal checks on an agent's code diff at submission (E.6-2, E.6-3). Pure rules, no I/O.

Stage E keeps two checks only:
- every changed file is inside the request's stack directory;
- the diff is no larger than the diff size limit of Stage C.

The full validation (Stage F.1) comes later and is not part of this module.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import PurePosixPath

# The same limit as the diff view (routers/requests_api.DIFF_LIMIT_BYTES). A test keeps the two values equal.
MAX_DIFF_BYTES = 200 * 1024


def stack_parts(stack_dir: str) -> tuple[str, ...]:
    """Path parts of a stack directory: '.' (the whole clone) or a relative folder such as 'stack/prod'.

    Absolute paths, parent references, drive letters, option-like values and the .git folder are refused.
    """
    text = stack_dir.strip().replace("\\", "/")
    if text in ("", ".", "./"):
        return ()
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts or ":" in text or text.startswith("-") or ".git" in path.parts:
        raise ValueError("stack directory must be a relative folder inside the repository.")
    parts = tuple(part for part in path.parts if part != ".")
    if not parts:
        raise ValueError("stack directory must be a relative folder inside the repository.")
    return parts


def files_outside_stack(files: Iterable[str], parts: tuple[str, ...]) -> tuple[str, ...]:
    """The changed files that are not inside the stack directory. Compares whole path parts, so
    'stack/development/x.tf' is outside 'stack/dev'."""
    return tuple(name for name in files if PurePosixPath(name).parts[: len(parts)] != parts)


def diff_too_large(patch: str) -> bool:
    return len(patch.encode("utf-8")) > MAX_DIFF_BYTES
