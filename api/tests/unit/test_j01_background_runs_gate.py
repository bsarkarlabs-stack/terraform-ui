"""T-J01 gate and bounds for the PostgreSQL background executor. Pure, no database and no app.main import."""

from __future__ import annotations

import pytest

from app.services.background_runs import PostgresBackgroundExecutor
from app.services.executor_bounded import ExecutorDisabled

ON = frozenset({"background_runs"})


@pytest.mark.parametrize("app_env", ["production", "staging", "uat", ""])
def test_t_j01_gate_01_outside_local_and_test_the_executor_refuses_to_start(app_env: str) -> None:
    with pytest.raises(ExecutorDisabled):
        PostgresBackgroundExecutor(None, app_env=app_env, features=ON)  # type: ignore[arg-type]


def test_t_j01_gate_02_with_the_flag_off_the_executor_refuses_to_start() -> None:
    with pytest.raises(ExecutorDisabled):
        PostgresBackgroundExecutor(None, app_env="local", features=frozenset())  # type: ignore[arg-type]


@pytest.mark.parametrize("app_env", ["local", "test"])
def test_t_j01_gate_03_local_or_test_with_the_flag_opens_the_gate(app_env: str) -> None:
    executor = PostgresBackgroundExecutor(None, app_env=app_env, features=ON)  # type: ignore[arg-type]
    assert executor is not None


@pytest.mark.parametrize("attempts", [0, 6])
def test_t_j01_gate_04_attempts_outside_the_bounds_are_refused(attempts: int) -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        PostgresBackgroundExecutor(None, app_env="local", features=ON, max_attempts=attempts)  # type: ignore[arg-type]
