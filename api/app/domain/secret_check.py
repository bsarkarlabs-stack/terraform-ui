"""Refuse values that look like secrets (B.8). Used on request input and on agent progress text.

Only the shape is checked: names such as token or password, and values in the format of known credentials.
A secret is referenced by name in the platform, never stored in a request or an event.
"""

from __future__ import annotations

import re
from typing import Any

SECRET_NAME = re.compile(r"secret|token|passw|credential|access[_-]?key|private[_-]?key", re.IGNORECASE)
SECRET_VALUE = re.compile(r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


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
