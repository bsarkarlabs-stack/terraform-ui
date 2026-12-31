"""J02 host checks: the fake sign-in starts a portal session that maps to a database user.

Runs on a host where app.main cannot be imported. The routers are mounted on a test-only app. The database is a
scripted fake connection that returns one user row, so the per-request read and the disabled-user refusal are checked
through the real current_identity. The SQL filter on status is checked by the PostgreSQL run in Docker, not here.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import session as session_module
from app.auth.oidc_fake import issue_test_token
from app.auth.session import SESSION_COOKIE, issue_session, read_session, session_key
from app.routers import identity_fake_api, me_api

LOCAL_IDP_KEY = "j02-session-test-idp-key-0123456789abcdef"  # test value, not a credential
LOCAL_SESSION_KEY = "j02-session-test-cookie-key-0123456789abcdef"  # test value, not a credential
LOGIN = "second-owner"
NOW = 1_800_000_000


class _Result:
    def __init__(self, value: Any) -> None:
        self.value = value

    def first(self) -> Any:
        return self.value


def _sql_with_literals(stmt: Any) -> str:
    try:
        return str(stmt.compile(compile_kwargs={"literal_binds": True}))
    except Exception:  # a bind type the default dialect cannot print: fall back to the parameter form
        return str(stmt)


class _Conn:
    """Answers the one users query. It honours the login and the active filter in the WHERE clause, so an unknown
    or disabled login gets no row, as PostgreSQL would answer."""

    def __init__(self, row: Any) -> None:
        self.row = row

    def execute(self, stmt: Any) -> _Result:
        text = str(stmt)
        if "users.login" not in text or self.row is None:
            return _Result(None)
        sql = _sql_with_literals(stmt)
        if f"'{self.row.login}'" not in sql:
            return _Result(None)
        if "'active'" in sql and self.row.status != "active":
            return _Result(None)
        return _Result(self.row)


class _Engine:
    def __init__(self, row: Any) -> None:
        self.row = row

    def connect(self) -> Any:
        row = self.row

        class _Ctx:
            def __enter__(self) -> _Conn:
                return _Conn(row)

            def __exit__(self, *exc: object) -> bool:
                return False

        return _Ctx()

    begin = connect


@pytest.fixture
def user() -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), login=LOGIN, status="active", platform_admin=False)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(identity_fake_api.LOCAL_KEY_ENV, LOCAL_IDP_KEY)
    monkeypatch.setenv(session_module.SESSION_KEY_ENV, LOCAL_SESSION_KEY)


def _client(
    user: SimpleNamespace, *, app_env: str = "local", flags: frozenset[str] = frozenset({"oidc_sign_in"})
) -> TestClient:
    app = FastAPI()
    app.state.app_settings = SimpleNamespace(features=flags, app_env=app_env, auth_mode="none")
    app.state.engine = _Engine(user)
    app.include_router(identity_fake_api.router)
    app.include_router(me_api.router)
    return TestClient(app, raise_server_exceptions=False)


def _idp_token() -> str:
    return issue_test_token(subject=LOGIN, expires_at=4_102_444_800, key=LOCAL_IDP_KEY.encode("utf-8"))


# Session token unit checks.


def test_session_key_only_in_local_or_test_and_only_when_long_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(session_module.SESSION_KEY_ENV, LOCAL_SESSION_KEY)
    assert session_key("local") == LOCAL_SESSION_KEY.encode("utf-8")
    assert session_key("test") is not None
    assert session_key("production") is None
    monkeypatch.setenv(session_module.SESSION_KEY_ENV, "short")
    assert session_key("local") is None


def test_session_round_trip_and_refusals() -> None:
    key = LOCAL_SESSION_KEY.encode("utf-8")
    uid = uuid.uuid4()
    token = issue_session(key, user_id=uid, login=LOGIN, now=NOW)
    claims = read_session(key, token, now=NOW + 1)
    assert claims is not None and claims.user_id == uid and claims.login == LOGIN
    assert read_session(key, token, now=NOW + session_module.SESSION_TTL_SECONDS + 1) is None
    assert read_session(b"another-key-that-is-long-enough-000000", token, now=NOW + 1) is None
    body, _, sig = token.partition(".")
    assert read_session(key, body + "." + "A" * len(sig), now=NOW + 1) is None
    assert read_session(key, "not-a-session", now=NOW + 1) is None


# Routes and the per-request database read.


def test_sign_in_sets_an_httponly_cookie_and_the_cookie_identifies_the_user(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    response = client.post("/api/v1/identity-fake/session", headers={"authorization": f"Bearer {_idp_token()}"})
    assert response.status_code == 200
    assert response.json() == {"login": LOGIN, "platform_admin": False}
    set_cookie = response.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in set_cookie and "httponly" in set_cookie and "samesite=lax" in set_cookie
    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json() == {"login": LOGIN, "platform_admin": False}


def test_sign_in_without_a_session_key_is_refused_with_503(
    user: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(identity_fake_api.LOCAL_KEY_ENV, LOCAL_IDP_KEY)
    monkeypatch.delenv(session_module.SESSION_KEY_ENV, raising=False)
    client = _client(user)
    response = client.post("/api/v1/identity-fake/session", headers={"authorization": f"Bearer {_idp_token()}"})
    assert response.status_code == 503
    assert "set-cookie" not in response.headers


def test_sign_in_is_refused_outside_local_and_test(user: SimpleNamespace, env: None) -> None:
    client = _client(user, app_env="production")
    response = client.post("/api/v1/identity-fake/session", headers={"authorization": f"Bearer {_idp_token()}"})
    assert response.status_code == 503


def test_a_disabled_user_loses_the_session_on_the_next_request(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    assert (
        client.post("/api/v1/identity-fake/session", headers={"authorization": f"Bearer {_idp_token()}"}).status_code
        == 200
    )
    assert client.get("/api/v1/me").status_code == 200
    user.status = "disabled"
    refused = client.get("/api/v1/me")
    assert refused.status_code == 401
    assert "authentication required" in refused.text


def test_a_tampered_session_cookie_is_refused_and_does_not_fall_back(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    client.cookies.set(SESSION_COOKIE, "forged.cookie")
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert "forged" not in response.text


def test_a_session_cookie_is_ignored_when_the_flag_is_off(user: SimpleNamespace, env: None) -> None:
    client = _client(user, flags=frozenset())
    key = LOCAL_SESSION_KEY.encode("utf-8")
    client.cookies.set(SESSION_COOKIE, issue_session(key, user_id=user.id, login=LOGIN))
    # With the flag off the cookie is not read, so auth_mode "none" applies and every call is refused.
    response = client.get("/api/v1/me")
    assert response.status_code == 401


def test_sign_out_clears_the_cookie(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    client.post("/api/v1/identity-fake/session", headers={"authorization": f"Bearer {_idp_token()}"})
    response = client.post("/api/v1/identity-fake/sign-out")
    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower() or "expires=" in response.headers["set-cookie"].lower()


def test_local_login_signs_in_an_active_user_and_sets_the_cookie(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    response = client.post("/api/v1/identity-fake/local-login", json={"login": LOGIN})
    assert response.status_code == 200
    assert response.json() == {"login": LOGIN, "platform_admin": False}
    assert client.get("/api/v1/me").json() == {"login": LOGIN, "platform_admin": False}


def test_local_login_refuses_an_unknown_or_disabled_login_without_a_cookie(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    user.login = "someone-else"  # the database has no active row for LOGIN any more
    response = client.post("/api/v1/identity-fake/local-login", json={"login": LOGIN})
    assert response.status_code == 401
    assert "set-cookie" not in response.headers
    user.login = LOGIN
    user.status = "disabled"
    disabled = client.post("/api/v1/identity-fake/local-login", json={"login": LOGIN})
    assert disabled.status_code == 401
    assert "set-cookie" not in disabled.headers


def test_local_login_is_refused_outside_local_and_test(user: SimpleNamespace, env: None) -> None:
    client = _client(user, app_env="production")
    assert client.post("/api/v1/identity-fake/local-login", json={"login": LOGIN}).status_code == 503


def test_local_login_rejects_extra_fields_and_unsafe_logins(user: SimpleNamespace, env: None) -> None:
    client = _client(user)
    assert client.post("/api/v1/identity-fake/local-login", json={"login": LOGIN, "role": "admin"}).status_code == 422
    assert client.post("/api/v1/identity-fake/local-login", json={"login": "a b"}).status_code == 422
