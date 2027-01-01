"""AWS profile mapping status: local file only. No credentials are read and no AWS call is made."""

from __future__ import annotations

import json
from pathlib import Path

from app.integrations.aws_profile import PROFILE_STATES, PROFILES_FILE_ENV, profile_state


def _file(tmp_path: Path, data: object) -> dict[str, str]:
    path = tmp_path / "aws-profiles.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return {PROFILES_FILE_ENV: str(path)}


def test_the_four_states(tmp_path: Path) -> None:
    environ = _file(tmp_path, {"profiles": {"prod-read": {"profile": "sbe-read"}}})

    assert profile_state(None, environ) == "no_reference"
    assert profile_state("prod-read", environ) == "mapped"
    assert profile_state("staging-read", environ) == "not_mapped"
    assert profile_state("prod-read", {}) == "not_mapped"  # no file configured: nothing is mapped
    assert set(PROFILE_STATES) == {"no_reference", "not_mapped", "file_unreadable", "mapped"}


def test_a_malformed_file_reads_as_unreadable_and_never_as_mapped(tmp_path: Path) -> None:
    environ = _file(tmp_path, ["not", "the", "shape"])
    assert profile_state("prod-read", environ) == "file_unreadable"


def test_the_status_never_reads_a_credential_or_a_profile_name(tmp_path: Path) -> None:
    environ = _file(tmp_path, {"profiles": {"prod-read": {"profile": "sbe-read"}}})
    state = profile_state("prod-read", environ)
    assert "sbe-read" not in state
    assert state in PROFILE_STATES
