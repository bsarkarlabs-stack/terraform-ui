"""Engine factory. One engine per process; connections are short (one request or one sweep = one transaction)."""

from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine

from app.db.tls import database_connect_args


def make_engine(url: str) -> Engine:
    # pool_pre_ping: a restarted database is detected on the next use instead of failing a request.
    environment = os.environ.get("APP_ENV", "local")
    connect_args = database_connect_args(
        environment=environment,
        url=url,
        ca_bundle=os.environ.get("SBE_DB_CA_BUNDLE") or None,
    )
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5, connect_args=connect_args)
