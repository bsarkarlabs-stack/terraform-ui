"""Refuse values that look like secrets (B.8). Used on request input and on agent progress text.

Two shapes are checked: values in the format of known credentials, and labelled assignments in free text
(for example "password = ...", "secret: ...", "api key: ...") with the label as a whole word.
A secret is referenced by name in the platform, never stored in a request or an event.
"""

from __future__ import annotations

import re
from typing import Any

SECRET_NAME = re.compile(r"secret|token|passw|credential|access[_-]?key|private[_-]?key", re.IGNORECASE)
SECRET_VALUE = re.compile(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
# A label, then "=" or ":", then a non-blank value. Prose such as "the password field is required" does not match.
SECRET_ASSIGNMENT = re.compile(
    r"(?:password|passwd|secret|token|api[ \t_-]?key|access[ \t_-]?key|private[ \t_-]?key)(?![A-Za-z0-9])"
    r"[ \t]*[:=][ \t]*\S",
    re.IGNORECASE,
)


def contains_secret(value: Any) -> bool:
    if isinstance(value, dict):
        return any(
            (isinstance(key, str) and SECRET_NAME.search(key) is not None) or contains_secret(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(contains_secret(item) for item in value)
    if isinstance(value, str):
        return SECRET_VALUE.search(value) is not None or SECRET_ASSIGNMENT.search(value) is not None
    return False
