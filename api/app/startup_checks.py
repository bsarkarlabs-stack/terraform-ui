"""Database checks before the API starts (I02, owned by Laptop 2). app/main.py calls `run_startup_checks` once.

NOT BUILT YET: no check runs. T-SI-07 (refuse an owner role) stays an expected failure until I02 adds it.
"""

from __future__ import annotations

from sqlalchemy import Engine

from app.config import AppSettings


def run_startup_checks(settings: AppSettings, engine: Engine | None) -> None:
    """Raise to refuse the start-up. Keep this name and signature: app/main.py depends on them."""
