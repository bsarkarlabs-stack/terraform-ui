"""Database TLS rules (I02-A, contract C4). Local development may use a plain connection."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse

_LOCAL_ENVS = frozenset({"local", "test"})


def _sslmode(url: str) -> str | None:
    query = parse_qs(urlparse(url).query)
    values = query.get("sslmode")
    if not values:
        return None
    return values[0]


def database_connect_args(*, environment: str, url: str, ca_bundle: str | Path | None = None) -> dict[str, str]:
    """Return connect args. Outside local development a verified TLS connection is required."""
    mode = _sslmode(url)
    bundle = str(ca_bundle).strip() if ca_bundle is not None else ""
    if environment in _LOCAL_ENVS:
        args: dict[str, str] = {}
        if mode:
            args["sslmode"] = mode
        if bundle:
            args["sslrootcert"] = bundle
        return args
    if mode != "verify-full":
        raise ValueError("TLS verify-full is required outside local development")
    if not bundle:
        raise ValueError("TLS CA bundle is required outside local development")
    return {"sslmode": "verify-full", "sslrootcert": bundle}
