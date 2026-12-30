"""PERF-01 helpers. Scripts talk only to 127.0.0.1 and never print secrets."""

from __future__ import annotations

import argparse
from urllib.parse import urlparse

ALLOWED_HOSTS = frozenset({"127.0.0.1"})


def local_base_url(raw: str) -> str:
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL scheme must be http or https")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("performance scripts run only against 127.0.0.1")
    if parsed.username or parsed.password:
        raise ValueError("credentials in the URL are refused")
    return raw.rstrip("/")


def add_base_url(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Must be http://127.0.0.1:<port>")
