"""Dynamic catalog: which AWS resource types the portal offers, read from the pinned provider snapshot.

Pure functions over the snapshot and the policy. No AWS call, no network, no credentials.

States:
- blocked: matches a blocked prefix. Never offered, even if enabled by mistake.
- enabled: the owner enabled it. A form is offered.
- discovered: in the pinned provider schema but not enabled. Visible, not requestable.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from app.registry import catalog_policy

SNAPSHOT_DIR = Path(__file__).parent / "provider_schema"
RESOURCE_TYPE_PATTERN = re.compile(r"^aws_[a-z0-9_]{1,80}$")
PRIMITIVE_KINDS = {"string": "text", "number": "number", "bool": "bool"}
State = Literal["discovered", "enabled", "blocked"]


class CatalogError(LookupError):
    """Raised with an HTTP-style status: 404 unknown type, 403 not requestable."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class CatalogItem:
    resource_type: str
    state: State
    description: str
    required: tuple[str, ...]
    argument_count: int
    nested_block_count: int


class Catalog:
    def __init__(self, snapshot: dict[str, Any]) -> None:
        self._version: str = snapshot["version"]
        self._resources: dict[str, dict[str, Any]] = snapshot["resources"]

    @property
    def provider_version(self) -> str:
        return self._version

    def state_of(self, resource_type: str) -> State | None:
        if resource_type not in self._resources:
            return None
        if resource_type.startswith(catalog_policy.BLOCKED_PREFIXES):
            return "blocked"
        if resource_type in catalog_policy.ENABLED:
            return "enabled"
        return "discovered"

    def items(self, state: State | None = None) -> list[CatalogItem]:
        found: list[CatalogItem] = []
        for name in sorted(self._resources):
            resource_state = self.state_of(name)
            if state is not None and resource_state != state:
                continue
            resource = self._resources[name]
            found.append(
                CatalogItem(
                    resource_type=name,
                    state=resource_state or "discovered",
                    description=resource.get("description", ""),
                    required=tuple(a["name"] for a in resource["arguments"] if a["required"]),
                    argument_count=len(resource["arguments"]),
                    nested_block_count=len(resource["nested_blocks"]),
                )
            )
        return found

    def form(self, resource_type: str) -> dict[str, Any]:
        """The generic form for an enabled type. Only primitive arguments; the rest are reported."""
        if not RESOURCE_TYPE_PATTERN.fullmatch(resource_type):
            raise CatalogError(404, "Unknown resource type.")
        state = self.state_of(resource_type)
        if state is None:
            raise CatalogError(404, "Unknown resource type.")
        if state != "enabled":
            raise CatalogError(403, "This resource type is not enabled for requests.")

        resource = self._resources[resource_type]
        wanted = set(catalog_policy.FORM_FIELDS.get(resource_type, ()))
        fields: list[dict[str, Any]] = []
        unsupported_required: list[str] = []
        for arg in resource["arguments"]:
            kind = PRIMITIVE_KINDS.get(arg["type"])
            if kind is None:
                if arg["required"]:
                    unsupported_required.append(arg["name"])
                continue
            if arg["required"] or arg["name"] in wanted:
                fields.append(
                    {
                        "name": arg["name"],
                        "kind": kind,
                        "required": arg["required"],
                        "description": arg["description"],
                    }
                )
        return {
            "resource_type": resource_type,
            "provider_version": self._version,
            "fields": fields,
            "unsupported_required": unsupported_required,
        }


def load_snapshot(path: Path) -> Catalog:
    return Catalog(json.loads(path.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def pinned_catalog() -> Catalog:
    """The catalog for the pinned provider version. Refuses to start on a version mismatch."""
    path = SNAPSHOT_DIR / f"aws-{catalog_policy.PROVIDER_VERSION}.json"
    catalog = load_snapshot(path)
    if catalog.provider_version != catalog_policy.PROVIDER_VERSION:
        raise RuntimeError("Provider snapshot version does not match the pinned version.")
    return catalog
