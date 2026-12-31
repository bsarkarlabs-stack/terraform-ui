"""Direct Local mode guard: refuse to work in a checkout that has uncommitted changes (pure rules).

The default is the isolated workspace. Direct Local lets the platform use a local checkout only when it is clean, so no
uncommitted work can be lost or mixed with a request's change. The caller reads `git status --porcelain` and passes
the text here. Nothing here runs git.
"""

from __future__ import annotations

REASON_DIRTY = "uncommitted_changes"
REASON_UNREADABLE = "status_unreadable"


class DirectLocalRefusal(ValueError):
    """A refusal. `reason` is a short code only; it never contains the paths in the checkout."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def require_clean_checkout(porcelain_status: str | None) -> None:
    """Accept only an empty status listing. Untracked files count as uncommitted work.

    `None` means the status could not be read, which is refused too.
    """
    if porcelain_status is None:
        raise DirectLocalRefusal(REASON_UNREADABLE)
    if porcelain_status.strip():
        raise DirectLocalRefusal(REASON_DIRTY)
