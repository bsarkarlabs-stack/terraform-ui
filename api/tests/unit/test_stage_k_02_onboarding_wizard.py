"""Stage K, K-2 (built, on main): the onboarding wizard is web code, so T-K-03 runs in the web test suite
(web/components/OnboardingSteps.test.tsx, run with `npm test` in web/).

This module checks from the API tier, without Node, that the wizard files are on main and that the web test file
still carries the T-K-03 tests. It does not check the wizard's behaviour; that is the web suite's job.
"""

from __future__ import annotations

from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[3] / "web"

WIZARD_FILES = (
    "app/onboarding/page.tsx",
    "components/OnboardingSteps.tsx",
    "components/OnboardingSteps.test.tsx",
    "lib/onboarding.ts",
    "lib/onboarding.test.ts",
)


@pytest.mark.parametrize("relative", WIZARD_FILES)
def test_stage_k_02_wizard_file_is_on_main(relative: str) -> None:
    assert (WEB / relative).is_file(), relative


def test_stage_k_02_the_web_test_file_carries_the_t_k_03_tests() -> None:
    source = (WEB / "components/OnboardingSteps.test.tsx").read_text(encoding="utf-8")

    assert "T-K-03" in source
    assert 'describe("OnboardingProgress (T-K-03)"' in source
    assert 'describe("PendingIntegrations (T-K-03)"' in source
