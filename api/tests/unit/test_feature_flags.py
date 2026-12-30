"""Feature flags (D-035): off by default, safe on a bad value, checked on the server."""

from __future__ import annotations

import uuid
from dataclasses import replace

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app import main
from app.auth.identity import Identity, current_identity
from app.config import AppSettings, ConfigError
from app.feature_flags import FEATURES, Feature, require_feature
from app.main import create_app
from app.store.requests import InMemoryRequestStore

FLAG = "project_activation"


def _client(*enabled: str, signed_in: bool = True) -> TestClient:
    settings = replace(AppSettings.from_env(), features=frozenset(enabled))
    app = create_app(store=InMemoryRequestStore(), app_settings=settings)
    if signed_in:
        app.dependency_overrides[current_identity] = lambda: Identity(uuid.UUID(int=1), "test-member", False)

    @app.get("/probe", dependencies=[Depends(require_feature(FLAG))])
    def probe() -> dict[str, bool]:
        return {"reached": True}

    return TestClient(app)


def test_every_feature_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SBE_FEATURE_FLAGS", raising=False)
    assert AppSettings.from_env().features == frozenset()
    body = _client().get("/api/v1/features").json()
    assert body == dict.fromkeys(FEATURES, False)


@pytest.mark.parametrize("raw", ["", "   ", ",", " , , "])
def test_an_empty_or_blank_value_turns_nothing_on(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("SBE_FEATURE_FLAGS", raw)
    assert AppSettings.from_env().features == frozenset()


def test_an_unaccepted_feature_can_be_on_in_the_test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("SBE_FEATURE_FLAGS", FLAG)
    assert AppSettings.from_env().features == {FLAG}


def test_a_missing_environment_name_counts_as_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("SBE_FEATURE_FLAGS", FLAG)
    with pytest.raises(ConfigError, match="only accepted features"):
        AppSettings.from_env()


def test_the_error_does_not_show_other_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    canary = "canary-value-for-this-test"
    monkeypatch.setenv("SBE_MCP_TOKEN", canary)
    monkeypatch.setenv("DATABASE_URL", f"postgresql://user:{canary}@db/sbe")
    monkeypatch.setenv("SBE_FEATURE_FLAGS", "not_a_feature")
    with pytest.raises(ConfigError) as caught:
        AppSettings.from_env()
    assert str(caught.value) == "SBE_FEATURE_FLAGS has unknown names: not_a_feature."
    assert canary not in str(caught.value.__cause__)


def test_a_route_answers_404_when_off_and_works_when_on() -> None:
    assert _client().get("/probe").status_code == 404
    assert _client(FLAG).get("/probe").json() == {"reached": True}
    assert _client(FLAG).get("/api/v1/features").json()[FLAG] is True


def test_one_flag_does_not_turn_on_another() -> None:
    assert _client("connection_tests").get("/probe").status_code == 404


def test_the_list_needs_a_signed_in_user() -> None:
    assert _client(signed_in=False).get("/api/v1/features").status_code == 401


def test_names_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_FEATURE_FLAGS", f" {FLAG} , connection_tests,")
    assert AppSettings.from_env().features == {FLAG, "connection_tests"}


def test_an_unknown_name_stops_the_start_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SBE_FEATURE_FLAGS", "project_activaton")
    with pytest.raises(ConfigError, match="unknown names"):
        AppSettings.from_env()
    with pytest.raises(KeyError):
        require_feature("project_activaton")


def test_only_an_accepted_feature_can_be_on_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SBE_STORE", "postgres")
    monkeypatch.setenv("SBE_FEATURE_FLAGS", FLAG)
    with pytest.raises(ConfigError, match="only accepted features"):
        AppSettings.from_env()

    monkeypatch.setitem(FEATURES, FLAG, Feature("K04", "accepted for this test", accepted=True))
    assert AppSettings.from_env().features == {FLAG}


def test_main_runs_the_startup_checks_and_can_be_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(settings: AppSettings, engine: object) -> None:
        raise ConfigError("refused by the start-up check")

    monkeypatch.setattr(main, "run_startup_checks", refuse)
    with pytest.raises(ConfigError, match="refused by the start-up check"):
        _client()
