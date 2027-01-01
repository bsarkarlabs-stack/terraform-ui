"""Git trust for one operation: a temporary config that trusts only a validated local source.

The API runs as a non-root user, and a mounted source is often owned by another user. git 2.47 ignores safe.directory
given on the command line, so trust is written to a temporary config file instead. Only the source's canonical work
tree and its .git folder are trusted, and only for the block that holds the file. Nothing is written to the user's
or the system's git configuration, and no wildcard trust is ever used.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

# The temporary git config of the operation in progress, if any. Set only by claim_git_config.
_GIT_CONFIG_FILE: ContextVar[str | None] = ContextVar("sbe_git_config_file", default=None)
_UNSAFE_CONFIG_CHARS = frozenset('"\\\n\r\t')


def current_config() -> str | None:
    """The temporary config active in this context, or None when no trust is in force."""
    return _GIT_CONFIG_FILE.get()


def canonical_trusted_paths(source: Path) -> tuple[str, ...]:
    """The source's resolved work tree and its .git folder: the only two paths one claim may trust.

    Returns () when either is a symlink, missing, or holds a character that cannot be written safely into git
    config. Nothing is trusted in that case, so git refuses the repository and the claim fails closed.
    """
    try:
        if source.is_symlink() or (source / ".git").is_symlink():
            return ()
        root = source.resolve(strict=True)
        git_dir = (source / ".git").resolve(strict=True)
    except OSError:
        return ()
    if git_dir != root / ".git" or not git_dir.exists():
        return ()
    paths = (root.as_posix(), git_dir.as_posix())
    if any(char in _UNSAFE_CONFIG_CHARS for path in paths for char in path):
        return ()
    return paths


@contextmanager
def claim_git_config(state: Path | None, trusted: tuple[str, ...]) -> Iterator[None]:
    """Run the git calls inside the block with a temporary config that trusts only `trusted`.

    The file has a random name and owner-only permissions, lives in the platform state folder, and is deleted when
    the block ends, including after an error. The user's and the system's git configuration are never changed.
    """
    if not trusted:
        yield
        return
    folder = (state / "gitcfg") if state is not None else Path(tempfile.gettempdir()) / "sbe-gitcfg"
    folder.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="claim-", suffix=".gitconfig", dir=folder)
    token = _GIT_CONFIG_FILE.set(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for path in trusted:
                handle.write(f"[safe]\n\tdirectory = {path}\n")
        yield
    finally:
        _GIT_CONFIG_FILE.reset(token)
        with contextlib.suppress(OSError):
            os.unlink(name)
