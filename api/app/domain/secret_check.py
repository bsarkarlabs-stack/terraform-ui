"""Refuse values that look like secrets (B.8). Used on request input and on agent progress text.

Only the shape is checked: names such as token or password, and values in the format of known credentials.
A secret is referenced by name in the platform, never stored in a request or an event.
"""

from __future__ import annotations

import re
from typing import Any

SECRET_NAME = re.compile(r"secret|token|passw|credential|access[_-]?key|private[_-]?key", re.IGNORECASE)
# Named value rules. The name is what a refusal may show; the matched text never is.
SECRET_VALUE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("aws-access-key-id", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github-token", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    # AWS temporary (STS) key IDs. Same handling as AKIA.
    ("aws-temporary-key-id", re.compile(r"ASIA[0-9A-Z]{16}")),
    # A credential-like label, then = or :, then a literal value of 6+ characters. A Terraform reference
    # (var.x, local.x, resource.name.attr) is not a literal value and is not flagged.
    (
        "labelled-secret-assignment",
        re.compile(
            r"(?i:[a-z0-9_-]*(?:password|passwd|secret|token|api[ _-]?key|access[ _-]?key|private[ _-]?key)[a-z0-9_-]*)"
            r"\s*[:=]\s*[\"']?"
            r"(?!(?i:[a-z_][a-z0-9_-]*(?:\.[a-z0-9_\[\]\"-]+)+)(?=[\s\"',;}]|$))"
            r"[^\s\"',;{}]{6,}"
        ),
    ),
    # A URL or DSN whose userinfo has a password: "scheme://user:password@". The password may contain "/" (a generated
    # password can), so it is any run up to "@" that stops at "?", "#" or whitespace. A query or fragment
    # ("https://host:443?user=bob@corp") therefore never matches, because the "?" or "#" ends the run first.
    # Credential-free URLs and scp-style git addresses have no "user:password@" part and are not flagged.
    # Known false positive (backlog): "http://host:8080/path:x@y" is flagged, because a path with ":" and a later "@"
    # looks like userinfo. Missing a real secret is worse than one false positive, so detection is kept.
    # Known false negative (backlog, PM decision): a password containing "#" or "?" is not flagged,
    # because the run stops there.
    (
        "connection-string-with-password",
        re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s/?#'\"@:]*:[^\s'\"?#@]+@"),
    ),
)
SECRET_VALUE = re.compile("|".join(f"(?:{pattern.pattern})" for _, pattern in SECRET_VALUE_RULES))


def secret_rules_in(text: str) -> tuple[str, ...]:
    """Names of the value rules that match the text, in rule order. Never the matched text itself."""
    return tuple(name for name, pattern in SECRET_VALUE_RULES if pattern.search(text) is not None)


def contains_secret(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            (isinstance(key, str) and SECRET_NAME.search(key) is not None) or contains_secret(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(contains_secret(item) for item in value)
    if isinstance(value, str):
        return SECRET_VALUE.search(value) is not None
    return False
