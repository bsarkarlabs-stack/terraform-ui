from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Registers the discovery tables (app/db/inventory.py) on the same metadata, so alembic check sees them.
import app.db.extensions  # noqa: E402,F401  registers its tables on the shared metadata
from app.db import inventory as _discovery_models  # noqa: E402,F401
from app.db.schema import metadata as target_metadata  # noqa: E402


def database_url() -> str:
    # A URL passed in the Alembic config by app.ops.managed_db wins. Otherwise migrations use the owner role
    # (DATABASE_URL_MIGRATE). DATABASE_URL (runtime role) is only a fallback.
    url = (
        config.attributes.get("database_url")
        or os.environ.get("DATABASE_URL_MIGRATE")
        or os.environ.get("DATABASE_URL")
    )
    if not url:
        raise RuntimeError("DATABASE_URL_MIGRATE is not set. Set it in the environment, never in alembic.ini.")
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        {"sqlalchemy.url": database_url()},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
