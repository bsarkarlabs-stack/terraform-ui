"""Unit tests for H5: project-scoped Terraform source resolution (`resolve_project_source`). Pure function: no database,
no network, no subprocess. Paths are temporary folders; nothing is read from them."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.discovery.config import ProjectSource, resolve_project_source

GLOBAL_SOURCE = "global-sample"  # the SBE_SOURCE_REPO value in the tests below is a fixed label, not a real path


def _global_environ(tmp_path: Path, app_env: str | None) -> dict[str, str]:
    environ = {"SBE_SOURCE_REPO": str(tmp_path / GLOBAL_SOURCE)}
    if app_env is not None:
        environ["APP_ENV"] = app_env
    return environ


# ---------------------------------------------------------------------------------------------------------------------
# H5 test 1: two projects with different sources never see each other's source


def test_H5_two_projects_with_different_connections_each_resolve_only_their_own_source(tmp_path: Path) -> None:
    source_a = tmp_path / "project-a-src"
    source_b = tmp_path / "project-b-src"
    environ = _global_environ(tmp_path, app_env="production")

    project_a = resolve_project_source(has_connection=True, connection_source=str(source_a), environ=environ)
    project_b = resolve_project_source(has_connection=True, connection_source=str(source_b), environ=environ)

    assert project_a.path == source_a
    assert project_b.path == source_b
    assert project_a.path != project_b.path
    assert project_a.origin == "connection" and project_b.origin == "connection"


def test_H5_a_project_never_gets_the_global_source_when_it_has_its_own_connection(tmp_path: Path) -> None:
    own = tmp_path / "own-src"
    environ = _global_environ(tmp_path, app_env="local")  # local: the global default exists and is set

    resolved = resolve_project_source(has_connection=True, connection_source=str(own), environ=environ)

    assert resolved.path == own
    assert resolved.path != tmp_path / GLOBAL_SOURCE


def test_H5_a_connection_without_its_own_source_is_not_configured_and_does_not_fall_back_to_the_global(
    tmp_path: Path,
) -> None:
    environ = _global_environ(tmp_path, app_env="local")

    for blank in (None, "", "   "):
        resolved = resolve_project_source(has_connection=True, connection_source=blank, environ=environ)
        assert resolved.path is None
        assert resolved.origin is None
        assert resolved.reason == "connection_without_source"


# ---------------------------------------------------------------------------------------------------------------------
# H5 test 2: a project with no connection gets an explicit not-configured result


@pytest.mark.parametrize("app_env", ["production", "test", "", "LOCAL", None])
def test_H5_a_project_without_a_connection_is_not_configured_outside_local_development(
    tmp_path: Path, app_env: str | None
) -> None:
    resolved = resolve_project_source(
        has_connection=False, connection_source=None, environ=_global_environ(tmp_path, app_env)
    )

    assert resolved.path is None
    assert resolved.origin is None
    assert resolved.reason == "no_connection"


def test_H5_a_project_without_a_connection_gets_no_source_even_when_the_global_value_is_set_in_production(
    tmp_path: Path,
) -> None:
    resolved = resolve_project_source(
        has_connection=False, connection_source=None, environ=_global_environ(tmp_path, "production")
    )
    assert resolved.public() == {"state": "not_configured", "origin": None, "reason": "no_connection"}


def test_H5_invalid_connection_source_is_not_configured_and_the_value_is_never_echoed(tmp_path: Path) -> None:
    remote_source = "https://example.invalid/acme/private-source.git"
    resolved = resolve_project_source(
        has_connection=True, connection_source=remote_source, environ=_global_environ(tmp_path, "local")
    )

    assert resolved.path is None
    assert resolved.reason == "connection_source_invalid"
    assert "example.invalid" not in repr(resolved)
    assert "example.invalid" not in str(resolved.public())


def test_H5_relative_connection_source_is_not_configured(tmp_path: Path) -> None:
    resolved = resolve_project_source(
        has_connection=True, connection_source="relative-src", environ=_global_environ(tmp_path, "production")
    )
    assert resolved.path is None
    assert resolved.reason == "connection_source_invalid"


# ---------------------------------------------------------------------------------------------------------------------
# H5 test 3: the global default is used only in the local development setting


def test_H5_the_global_default_is_used_only_in_the_local_development_setting(tmp_path: Path) -> None:
    resolved = resolve_project_source(
        has_connection=False, connection_source=None, environ=_global_environ(tmp_path, "local")
    )

    assert resolved.path == tmp_path / GLOBAL_SOURCE
    assert resolved.origin == "local_default"
    assert resolved.reason == "resolved"


def test_H5_local_development_without_a_global_value_is_not_configured(tmp_path: Path) -> None:
    resolved = resolve_project_source(has_connection=False, connection_source=None, environ={"APP_ENV": "local"})
    assert resolved.path is None
    assert resolved.reason == "no_local_default"


def test_H5_local_development_with_an_invalid_global_value_is_not_configured_and_not_echoed(tmp_path: Path) -> None:
    environ = {"APP_ENV": "local", "SBE_SOURCE_REPO": "https://example.invalid/acme/src.git"}
    resolved = resolve_project_source(has_connection=False, connection_source=None, environ=environ)

    assert resolved.path is None
    assert resolved.reason == "local_default_invalid"
    assert "example.invalid" not in str(resolved.public())


def test_H5_the_global_value_is_not_read_for_a_project_with_a_connection_outside_local_development(
    tmp_path: Path,
) -> None:
    environ = _global_environ(tmp_path, "production")
    resolved = resolve_project_source(has_connection=True, connection_source=None, environ=environ)

    assert resolved.path is None
    assert resolved.origin is None


# ---------------------------------------------------------------------------------------------------------------------
# Sanitized view


def test_H5_public_view_never_contains_the_local_path(tmp_path: Path) -> None:
    own = tmp_path / "private-src"
    resolved: ProjectSource = resolve_project_source(
        has_connection=True, connection_source=str(own), environ=_global_environ(tmp_path, "production")
    )

    assert resolved.public() == {"state": "configured", "origin": "connection", "reason": "resolved"}
    assert str(own) not in str(resolved.public())
    assert str(own) not in repr(resolved)
