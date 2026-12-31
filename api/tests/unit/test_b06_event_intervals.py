"""B.7 stream timing (master 17.8): the stream polls once a second and sends a keep-alive comment every 15 seconds.

These are constants and defaults only, so no database is needed. The replay and reconnect rules are in
tests/db/test_sweep_and_live.py.
"""

from __future__ import annotations

import inspect

from app.routers.events_api import KEEPALIVE_SECONDS, POLL_SECONDS, stream_events


def test_keepalive_comment_is_sent_every_fifteen_seconds() -> None:
    assert KEEPALIVE_SECONDS == 15.0


def test_default_poll_interval_is_one_second_and_the_stream_uses_both_defaults() -> None:
    assert POLL_SECONDS == 1.0
    parameters = inspect.signature(stream_events).parameters
    assert parameters["poll_seconds"].default == POLL_SECONDS
    assert parameters["keepalive_seconds"].default == KEEPALIVE_SECONDS
