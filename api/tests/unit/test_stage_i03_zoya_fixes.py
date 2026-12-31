"""Stage I03 fixes from the static review: benign-shape bypass and the unscreened reference name.

Host-runnable: no database, no Docker, no network, no app.main import. Credential-shaped values are built at runtime
from parts (test-only), so no secret-shaped literal sits in the source.
"""

from __future__ import annotations

import logging
from typing import Any

import pytest

from app.secrets import reference as reference_store
from app.secrets.write_only import ReferenceRefusedError, write_secret_value
from app.security.redaction import looks_like_secret, redact_text

FAKE_AKIA = "AKIA" + "0" * 16  # test-only, matches the AKIA rule shape
FAKE_GHP = "ghp_" + "b" * 24  # test-only, matches the GitHub token rule shape


class _RecordingProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def put_secret_value(self, name: str, value: str) -> dict[str, str]:
        self.calls.append((name, value))
        return {"Name": name}


@pytest.fixture(autouse=True)
def _clean_references() -> Any:
    reference_store.reset_references()
    yield
    reference_store.reset_references()


# Fix 1: a benign tokenizer, token-count or lifetime shape must not hide a secret placed after it.


@pytest.mark.parametrize(
    "text",
    [
        f"tokenizer={FAKE_AKIA}",
        f"tokenizer = {FAKE_AKIA}",
        f"tokenizer={FAKE_GHP}",
        f"tokenizer=cfg-{FAKE_AKIA}",
    ],
    ids=["akia", "akia-spaced", "github-token", "prefixed-akia"],
)
def test_tokenizer_label_does_not_hide_a_secret_shape(text: str) -> None:
    assert looks_like_secret(text)
    assert redact_text(text) == "[redacted]"


@pytest.mark.parametrize(
    "text",
    [
        "tokenizer=cl100k_base",
        "tokenizer: o200k_base",
        "token_count=4096",
        "token-count: 128000",
        "lifetime_hours=8",
        "session_lifetime: 24",
        "max_lifetime=12",
    ],
    ids=["tokenizer-eq", "tokenizer-colon", "token-count", "token-count-dash", "lifetime-hours", "session", "max"],
)
def test_normal_tokenizer_counts_and_lifetimes_still_pass(text: str) -> None:
    assert not looks_like_secret(text)
    assert redact_text(text) == text


# Fix 2: the reference name is screened at write, before storing, listing or logging.


def test_secret_pasted_into_the_reference_name_is_refused_and_not_stored(caplog: pytest.LogCaptureFixture) -> None:
    provider = _RecordingProvider()
    caplog.set_level(logging.DEBUG, logger="sbe.secrets")
    with pytest.raises(ReferenceRefusedError) as refusal:
        write_secret_value(reference=FAKE_AKIA, value="a-benign-value", provider=provider, project="demo")
    assert FAKE_AKIA not in str(refusal.value)
    assert provider.calls == []
    assert reference_store.list_references(project="demo") == ()
    assert FAKE_AKIA not in caplog.text


def test_refused_reference_is_not_echoed_in_the_message_for_a_github_token() -> None:
    with pytest.raises(ReferenceRefusedError) as refusal:
        write_secret_value(reference=FAKE_GHP, value="a-benign-value", provider=_RecordingProvider(), project="demo")
    assert FAKE_GHP not in str(refusal.value)


def test_ordinary_reference_name_is_stored_and_only_the_fingerprint_is_returned() -> None:
    provider = _RecordingProvider()
    receipt = write_secret_value(reference="mcp-ref", value="benign-value", provider=provider, project="demo")
    assert set(receipt) == {"fingerprint"}
    assert provider.calls == [("demo:mcp-ref", "benign-value")]
    assert [item.name for item in reference_store.list_references(project="demo")] == ["mcp-ref"]


def test_refusal_is_a_value_error_so_existing_callers_still_fail_closed() -> None:
    with pytest.raises(ValueError):
        write_secret_value(reference=FAKE_AKIA, value="a-benign-value", provider=_RecordingProvider(), project="demo")
