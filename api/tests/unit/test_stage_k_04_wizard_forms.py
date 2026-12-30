"""Stage K, K-4 (environment and stack forms in the wizard): unit-tier check for T-K-09 only.

- T-K-07 and T-K-08 are web tests (the forms and the refused-create behaviour in the Connect step). They run in the web
  suite (web/components/OnboardingSteps.test.tsx once K-4 adds them), not in this API tier.
- T-K-09 is checked here as source text. The stale "There is no endpoint" reasons must be gone (D-031).
"""

from __future__ import annotations

from pathlib import Path

WEB = Path(__file__).resolve().parents[3] / "web"
STALE_PENDING_REASONS = (
    "There is no endpoint to create a target.",
    "There is no stack endpoint.",
)


def test_stage_k_04_t_k_09_pending_integrations_no_longer_say_there_is_no_endpoint() -> None:
    source = (WEB / "lib/onboarding.ts").read_text(encoding="utf-8")

    for stale in STALE_PENDING_REASONS:
        assert stale not in source, stale
