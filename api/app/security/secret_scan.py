"""Leak scanner for logs, events and workspaces (SI-7.1, contract C5).

`scan` walks the given paths and reports a hit for every file that contains a planted sentinel or a
real-looking secret. Hit records name the path and the rule; they never include the matched text.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.security.redaction import looks_like_secret


@dataclass(frozen=True)
class ScanHit:
    path: str
    rule: str


@dataclass(frozen=True)
class ScanResult:
    hits: tuple[ScanHit, ...]


def _files(paths: Iterable[Path | str]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            found.append(path)
        elif path.is_dir():
            found.extend(sorted(child for child in path.rglob("*") if child.is_file()))
    return found


def scan(*, paths: Sequence[Path | str], sentinels: Sequence[str] = ()) -> ScanResult:
    """Scan files under `paths`. A file with a sentinel or a real-looking secret is one hit."""
    hits: list[ScanHit] = []
    markers = tuple(marker for marker in sentinels if marker)
    for file_path in _files(paths):
        try:
            text = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        rule: str | None = None
        if any(marker in text for marker in markers):
            rule = "sentinel"
        elif looks_like_secret(text):
            rule = "secret-pattern"
        if rule is not None:
            hits.append(ScanHit(path=str(file_path), rule=rule))
    return ScanResult(hits=tuple(hits))
