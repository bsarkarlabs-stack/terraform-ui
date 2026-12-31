"""Write-only secret input (SI-6.2, contract C5).

`write_secret_value` accepts a value up to 64 KiB, stores it in the stub provider, and returns only a
fingerprint. The value is never logged, never placed on the receipt, and never kept in the reference table.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from app.secrets.aws_secrets_manager import AwsSecretsManagerProvider
from app.secrets.reference import store_reference
from app.security.redaction import looks_like_secret

logger = logging.getLogger("sbe.secrets")

MAX_SECRET_BYTES = 64 * 1024


class PayloadTooLargeError(Exception):
    """The secret value is larger than 64 KiB."""


class ReferenceRefusedError(ValueError):
    """The reference name holds a secret-shaped value. The name is never echoed or logged."""


class MemoryStubClient:
    """In-process stub used when the caller does not pass a provider. No network."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def put_secret_value(self, name: str, value: str) -> dict[str, str]:
        self.values[name] = value
        return {"Name": name}


_default_provider = AwsSecretsManagerProvider(client=MemoryStubClient())


def fingerprint_of(value: str) -> str:
    """SHA-256 hex digest of the UTF-8 value. The digest is not reversible to the value."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _as_writer(provider: Any) -> Any:
    if provider is None:
        return _default_provider
    return provider


def write_secret_value(*, reference: str, value: str, provider: Any = None, project: str = "") -> dict[str, str]:
    """Store `value` under `reference` and return `{"fingerprint": ...}` only."""
    encoded = value.encode("utf-8")
    if len(encoded) > MAX_SECRET_BYTES:
        raise PayloadTooLargeError("secret value exceeds 64 KB")
    if not reference or not reference.strip():
        raise ValueError("reference is required")
    # The name is stored, listed and logged, so it gets the same screen as a value before anything is written.
    if looks_like_secret(reference):
        raise ReferenceRefusedError("reference name refused")
    digest = fingerprint_of(value)
    writer = _as_writer(provider)
    put = getattr(writer, "put_secret_value", None)
    if put is None:
        raise TypeError("provider must accept put_secret_value")
    stored_name = f"{project}:{reference}" if project else reference
    put(stored_name, value)
    store_reference(reference, digest, project=project)
    logger.info("secret stored reference=%s fingerprint=%s", reference, digest)
    return {"fingerprint": digest}
