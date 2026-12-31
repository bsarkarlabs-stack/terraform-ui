"""Decide whether text holds a real-looking secret (T-I03).

Benign tokenizer names, token counts and numeric lifetimes stay valid. Similar real-value patterns
(access keys, labelled secret assignments, private-key blocks) are blocked. This module does not
change `app.domain.secret_check`; it applies that checker and then restores the benign cases.
"""

from __future__ import annotations

import re

from app.domain.secret_check import contains_secret

# tokenizer / token_count / lifetime with a short or numeric value are operational, not credentials.
_BENIGN = re.compile(
    r"(?i)\b(?:"
    r"tokenizer\s*[:=]\s*[A-Za-z0-9._-]{1,64}"
    r"|token[_-]?counts?\s*[:=]\s*\d{1,12}"
    r"|(?:session[_-]?|max[_-]?|agent[_-]?)?lifetime(?:[_-]?hours?)?\s*[:=]\s*\d{1,12}"
    r")\b"
)


def _without_benign(text: str) -> str:
    def _blank(match: re.Match[str]) -> str:
        # Only the value after "=" or ":" is checked, so the label ("token" in "tokenizer") is not read as a secret
        # name. "tokenizer=AKIA..." keeps its match because its value holds an AKIA shape.
        value = re.split(r"[:=]", match.group(0), maxsplit=1)[-1]
        return match.group(0) if contains_secret(value) else " "

    return _BENIGN.sub(_blank, text)


def looks_like_secret(value: object) -> bool:
    """True when `value` holds a real-looking secret after benign tokenizer and lifetime cases are removed."""
    if isinstance(value, dict):
        return any(looks_like_secret(item) for item in value.values())
    if isinstance(value, list):
        return any(looks_like_secret(item) for item in value)
    if isinstance(value, str):
        return contains_secret(_without_benign(value))
    return False


def redact_text(text: str) -> str:
    """Replace a blocked string with a fixed marker. Benign text is returned unchanged."""
    if looks_like_secret(text):
        return "[redacted]"
    return text
