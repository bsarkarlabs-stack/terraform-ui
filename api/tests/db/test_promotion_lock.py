"""F05: the PostgreSQL advisory lock is exclusive per key and waits a bounded time."""

from __future__ import annotations

import pytest
from sqlalchemy import Engine

from app.services.local_promotion import PromotionError, postgres_lock


def test_advisory_lock_excludes_a_second_holder_then_releases(app_engine: Engine) -> None:
    first, second = postgres_lock(app_engine), postgres_lock(app_engine, wait_seconds=0.3)
    with first("sbe-promote:a"):
        with pytest.raises(PromotionError, match="promotion_busy"), second("sbe-promote:a"):
            pass
        with second("sbe-promote:b"):
            pass
    with second("sbe-promote:a"):
        pass
