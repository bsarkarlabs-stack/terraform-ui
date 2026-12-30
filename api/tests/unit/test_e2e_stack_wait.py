"""Guard tests for the acceptance stack's health wait (TEST-ONLY). No Docker, no network, no real sleeping.

The 180 s budget counts awake time only. A laptop that enters standby during the wait must not use up the budget, and
an API that never becomes healthy must still fail when the awake budget is spent.
"""

from __future__ import annotations

from collections.abc import Callable
from http.client import RemoteDisconnected

import pytest

from tests.e2e import stack

BUDGET = 180
SUSPENSION = 200.0


class FakeHost:
    """A fake clock with a fake /health. A suspension moves the clock once, during the first sleep after `at`."""

    def __init__(self, healthy: Callable[[float], bool], suspend_at: float | None = None) -> None:
        self.now = 1000.0
        self.awake = 0.0
        self.calls = 0
        self._healthy = healthy
        self._suspend_at = suspend_at

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        self.awake += seconds
        if self._suspend_at is not None and self.awake >= self._suspend_at:
            self.now += SUSPENSION
            self._suspend_at = None

    def urlopen(self, url: str, timeout: float) -> FakeHost:
        self.calls += 1
        if self._healthy(self.awake):
            return self
        self.now += timeout
        self.awake += timeout
        raise RemoteDisconnected("closed")

    status = 200

    def __enter__(self) -> FakeHost:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


@pytest.fixture
def install(monkeypatch: pytest.MonkeyPatch) -> Callable[[FakeHost], FakeHost]:
    def _install(host: FakeHost) -> FakeHost:
        # Replace the names inside the driver only, so pytest keeps the real clock.
        monkeypatch.setattr(stack, "time", host)
        monkeypatch.setattr(stack.urllib.request, "urlopen", host.urlopen)
        return host

    return _install


def test_healthy_immediately(install: Callable[[FakeHost], FakeHost], capsys: pytest.CaptureFixture[str]) -> None:
    host = install(FakeHost(healthy=lambda awake: True))

    stack.wait_api_health()

    assert host.calls == 1
    assert host.awake == 0
    assert capsys.readouterr().err == ""


def test_never_healthy_while_awake_fails_at_the_budget(
    install: Callable[[FakeHost], FakeHost], capsys: pytest.CaptureFixture[str]
) -> None:
    host = install(FakeHost(healthy=lambda awake: False))

    with pytest.raises(SystemExit) as failure:
        stack.wait_api_health()

    assert str(failure.value) == "API did not become healthy within 180 s (RemoteDisconnected)"
    assert host.awake == BUDGET
    assert capsys.readouterr().err == ""


def test_suspension_then_healthy_succeeds(
    install: Callable[[FakeHost], FakeHost], capsys: pytest.CaptureFixture[str]
) -> None:
    host = install(FakeHost(healthy=lambda awake: awake >= 12, suspend_at=8))

    stack.wait_api_health()

    assert host.now - 1000.0 > BUDGET  # the wall clock passed the budget; the awake time did not
    assert host.awake == 12
    assert "host suspended for about 200 s" in capsys.readouterr().err


def test_suspension_then_never_healthy_fails_after_the_awake_budget(
    install: Callable[[FakeHost], FakeHost], capsys: pytest.CaptureFixture[str]
) -> None:
    host = install(FakeHost(healthy=lambda awake: False, suspend_at=8))

    with pytest.raises(SystemExit) as failure:
        stack.wait_api_health()

    assert str(failure.value) == (
        "API did not become healthy within 180 s (RemoteDisconnected; host suspended for about 200 s, not counted)"
    )
    assert host.awake == BUDGET
    assert "host suspended for about 200 s" in capsys.readouterr().err
