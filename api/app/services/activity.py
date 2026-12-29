"""Activity log for MCP calls: one line per call, written to work/_activity.log.

The owner keeps this file open in Cursor. Cursor reloads a file when it changes on disk, so every
call (from Claude Code or from the Cursor agent) shows up there as it happens.

What is written: time, tool name, request id, holder name, outcome and a short, safe detail.
What is never written: lease tokens, diff or patch text, configuration values, or the MCP token.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

ACTIVITY_FILE = "_activity.log"  # starts with "_", so it can never be a request folder
MAX_DETAIL = 160


def _clean(value: object) -> str:
    """One line, no tabs or pipes that would break the columns, capped in length."""
    text = " ".join(str(value).split())
    return text.replace("|", "/")[:MAX_DETAIL] or "-"


class ActivityLog:
    def __init__(self, folder: Path) -> None:
        self._path = folder / ACTIVITY_FILE
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def record(self, tool: str, request_id: str | None, holder: str | None, outcome: str, detail: str) -> None:
        stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
        line = " | ".join(
            [stamp, _clean(tool), _clean(request_id or "-"), _clean(holder or "-"), _clean(outcome), _clean(detail)]
        )
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
