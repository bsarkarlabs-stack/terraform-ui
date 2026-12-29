"""Compact `terraform providers schema -json` for the AWS provider into the catalog snapshot.

Keeps only what the catalog needs for each resource type:
- a short plain-text description (Markdown removed, length capped; the web shows it as text only);
- top-level arguments: required or optional. Computed-only attributes are dropped;
- the names of nested blocks (their fields are not in the first form slice).

Usage: python compact_provider_schema.py <schema.json> <out.json> <provider-version>
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

PROVIDER_KEY = "registry.terraform.io/hashicorp/aws"
MAX_DESCRIPTION = 240


def plain(text: str) -> str:
    """Strip Markdown so descriptions are plain text, then cap the length."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_#>|]+", "", text)
    text = " ".join(text.split())
    return text[:MAX_DESCRIPTION]


def type_name(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        if value[0] in ("list", "set", "map") and len(value) > 1:
            return f"{value[0]}({type_name(value[1])})"
        if value[0] == "object":
            return "object"
    return "unknown"


def compact(schema: dict[str, Any], version: str) -> dict[str, Any]:
    provider = schema["provider_schemas"][PROVIDER_KEY]
    resources: dict[str, Any] = {}
    for name, resource in sorted(provider.get("resource_schemas", {}).items()):
        block = resource.get("block", {})
        arguments = []
        for attr_name, attr in sorted(block.get("attributes", {}).items()):
            if not (attr.get("required") or attr.get("optional")):
                continue  # computed-only: set by AWS, never by a request
            arguments.append(
                {
                    "name": attr_name,
                    "required": bool(attr.get("required")),
                    "type": type_name(attr.get("type")),
                    "description": plain(attr.get("description", "")),
                }
            )
        resources[name] = {
            "description": plain(block.get("description", "")),
            "arguments": arguments,
            "nested_blocks": sorted(block.get("block_types", {}).keys()),
        }
    return {
        "provider": "hashicorp/aws",
        "version": version,
        "resource_count": len(resources),
        "resources": resources,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage: compact_provider_schema.py <schema.json> <out.json> <version>", file=sys.stderr)
        return 2
    schema = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    snapshot = compact(schema, argv[3])
    Path(argv[2]).write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"resources: {snapshot['resource_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
