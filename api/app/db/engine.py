"""Engine factory. One engine per process; connections are short (one request or one sweep = one transaction)."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine


def make_engine(url: str) -> Engine:
    # pool_pre_ping: a restarted database is detected on the next use instead of failing a request.
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
