"""Per-project workspace mode (pure rules, no I/O).

isolated: the request works in its own clone of the linked source (the default, unchanged).
worktree: the request works in a `git worktree` of the linked source, created from the source's committed HEAD on the
request's feature branch. The source checkout's files, index and current branch are never touched.

Nothing here runs git or reads the database.
"""

from __future__ import annotations

ISOLATED = "isolated"
WORKTREE = "worktree"
DEFAULT_MODE = ISOLATED
MODES: tuple[str, ...] = (ISOLATED, WORKTREE)
REASON_UNKNOWN_MODE = "unknown_workspace_mode"


def is_valid_mode(value: object) -> bool:
    return isinstance(value, str) and value in MODES
