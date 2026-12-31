"""Named Source Registry (D6, approved as an optional local integration).

The operator lists local Terraform source repositories by name in one JSON file outside the project. A repository
connection stores only the name. The platform never accepts a path from the UI, and never returns a path to the UI.

File format (SBE_SOURCE_REGISTRY_FILE):
    {"sources": {"<name>": {"path": "<absolute local repository folder>"}}}

Rules:
- A name is lowercase letters, digits and dashes, 1 to 63 characters.
- A path must be absolute and local. A URL or SSH address is refused, and so is a folder that is not a Git repository.
- An entry that breaks a rule is left out. The rejected value is never echoed.
- Unset or blank means no registry: nothing is linked.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from app.discovery.config import ConnectionDetailError, local_source_path

REGISTRY_FILE_ENV: Final = "SBE_SOURCE_REGISTRY_FILE"
SOURCE_NAME_PATTERN: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


class RegistryError(ValueError):
    """The registry file cannot be read or is not the expected shape. The message never includes its content."""


def _is_git_repository(path: Path) -> bool:
    return (path / ".git").exists() or (path / "HEAD").is_file()


def parse_registry(data: object) -> dict[str, Path]:
    """Valid entries only. Pure: no file access, no git call beyond checking the folder shape."""
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        raise RegistryError("registry_shape")
    sources: dict[str, Path] = {}
    for name, entry in data["sources"].items():
        if not isinstance(name, str) or SOURCE_NAME_PATTERN.fullmatch(name) is None:
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            continue
        try:
            path = local_source_path(entry["path"])
        except ConnectionDetailError:
            continue
        if path is None or not path.is_dir() or not _is_git_repository(path):
            continue
        sources[name] = path
    return sources


def load_registry(environ: Mapping[str, str]) -> dict[str, Path]:
    """The registry named by SBE_SOURCE_REGISTRY_FILE. Empty when unset. Read on each call, so edits apply at once."""
    location = (environ.get(REGISTRY_FILE_ENV) or "").strip()
    if not location:
        return {}
    file = Path(location)
    if not file.is_absolute() or not file.is_file():
        raise RegistryError("registry_unreadable")
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RegistryError("registry_unreadable") from exc
    return parse_registry(data)


def linked_path(name: str | None, environ: Mapping[str, str]) -> str | None:
    """The path of a linked source name, as a string for the resolver. None when the name is not in the registry."""
    if not name:
        return None
    try:
        path = load_registry(environ).get(name)
    except RegistryError:
        return None
    return None if path is None else str(path)
