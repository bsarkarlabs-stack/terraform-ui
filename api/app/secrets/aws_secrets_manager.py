"""AWS Secrets Manager provider with a stub client only (SI-6.1).

This module never opens a network connection and never constructs a real AWS client. Tests pass a stub
whose `put_secret_value` stores the value in memory. A missing client is refused.
"""

from __future__ import annotations

from typing import Any, Protocol


class SecretsManagerClient(Protocol):
    def put_secret_value(self, name: str, value: str) -> dict[str, str]: ...


class AwsSecretsManagerProvider:
    """Write-only adapter. The stub client holds values; this object never returns them."""

    def __init__(self, client: Any) -> None:
        if client is None:
            raise ValueError("a stub client is required; live AWS is not used")
        self._client = client

    def put_secret_value(self, name: str, value: str) -> None:
        self._client.put_secret_value(name, value)

    def __repr__(self) -> str:
        return "AwsSecretsManagerProvider(stub)"
