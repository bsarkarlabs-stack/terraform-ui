"""Simulated protected-workflow dispatch (G01, master §8).

`build_dispatch` produces a request shaped like the GitHub `workflow_dispatch` REST call: the workflow ref goes in
`ref`, the source commit and the other bound values go in `inputs`. The two controls are never merged.

`DummyProtectedWorkflow` is the dummy adapter. It is in memory and makes no network call. It has no live fallback.
Its receipts are labelled `simulated`. Real GitHub returns no run id on dispatch, so the real run is correlated
by the `correlation_id` input that the workflow echoes back in its callback (see run_correlation.py).

Secret values never enter an input. A secret is passed only as a reference name, resolved through the I03
reference interface (`app.secrets.reference`), which holds a fingerprint and never the value.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, field
from itertools import count
from typing import Any

from app.secrets.reference import ReferenceNotFoundError, ReferenceRevokedError, resolve_reference
from app.security.redaction import looks_like_secret
from app.stage_g.source_binding import Expectation, SourceBinding, check_binding

CORRELATION_ID = re.compile(r"^[0-9a-f]{32}$")
REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
REFERENCE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$")


class DispatchRefusedError(Exception):
    """The dispatch was refused. The message is a fixed reason and never contains a submitted value."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"dispatch refused: {reason}")
        self.reason = reason


class SecretInPayloadError(Exception):
    """A payload holds a value that looks like a secret. It is refused. The value is never echoed."""

    def __init__(self) -> None:
        super().__init__("payload refused: secret-like value")


@dataclass(frozen=True)
class DispatchRequest:
    """`ref` is the workflow ref. `inputs` holds only bound values and reference names."""

    ref: str
    inputs: Mapping[str, str]


@dataclass(frozen=True)
class DispatchReceipt:
    run_id: int
    ref: str
    correlation_id: str
    source_sha: str
    simulated: bool = True


def refuse_secret_payload(payload: Any) -> None:
    """Raise SecretInPayloadError when any string value in the payload looks like a real secret (I03 rules)."""
    if looks_like_secret(payload):
        raise SecretInPayloadError()


def build_dispatch(
    binding: SourceBinding,
    expected: Expectation,
    *,
    request_id: str,
    correlation_id: str,
    secret_reference: str,
    reference_project: str = "",
) -> DispatchRequest:
    """Check the binding, resolve the secret reference, and return the dispatch request. Raises on any refusal."""
    check_binding(binding, expected)
    if not REQUEST_ID.fullmatch(request_id):
        raise DispatchRefusedError("request id")
    if not CORRELATION_ID.fullmatch(correlation_id):
        raise DispatchRefusedError("correlation id")
    if not REFERENCE_NAME.fullmatch(secret_reference) or looks_like_secret(secret_reference):
        raise DispatchRefusedError("secret reference name")
    try:
        resolve_reference(secret_reference, project=reference_project)
    except ReferenceRevokedError as error:
        raise DispatchRefusedError("secret reference revoked") from error
    except ReferenceNotFoundError as error:
        raise DispatchRefusedError("secret reference unknown") from error

    inputs: dict[str, str] = {
        "request_id": request_id,
        "correlation_id": correlation_id,
        "tenant_id": binding.tenant_id,
        "account_id": binding.account_id,
        "role_ref": binding.role_ref,
        "backend": binding.backend,
        "source_sha": binding.source_sha,
        "secret_reference": secret_reference,
    }
    refuse_secret_payload(inputs)
    return DispatchRequest(ref=binding.workflow_ref, inputs=inputs)


@dataclass
class DummyProtectedWorkflow:
    """Dummy `workflow_dispatch` endpoint for one protected workflow. In memory. No network. No live fallback."""

    default_ref: str
    _ids: count[int] = field(default_factory=lambda: count(1000))
    _lock: threading.Lock = field(default_factory=threading.Lock)
    requests: list[DispatchRequest] = field(default_factory=list)

    def dispatch(self, request: DispatchRequest) -> DispatchReceipt:
        if request.ref != self.default_ref:
            raise DispatchRefusedError("workflow ref is not the default branch")
        refuse_secret_payload(dict(request.inputs))
        correlation_id = request.inputs.get("correlation_id", "")
        source_sha = request.inputs.get("source_sha", "")
        if not CORRELATION_ID.fullmatch(correlation_id):
            raise DispatchRefusedError("correlation id")
        with self._lock:
            self.requests.append(request)
            run_id = next(self._ids)
        return DispatchReceipt(
            run_id=run_id,
            ref=request.ref,
            correlation_id=correlation_id,
            source_sha=source_sha,
        )
