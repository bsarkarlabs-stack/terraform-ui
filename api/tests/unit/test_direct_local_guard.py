"""Direct Local mode refuses any checkout with uncommitted or untracked changes. Pure rules, no git."""

import pytest

from app.domain.direct_local import REASON_DIRTY, REASON_UNREADABLE, DirectLocalRefusal, require_clean_checkout


def test_empty_status_is_accepted() -> None:
    require_clean_checkout("")
    require_clean_checkout("\n")


@pytest.mark.parametrize(
    "status",
    [" M network/main.tf\n", "?? notes.txt\n", "A  new.tf\n", "UU conflict.tf\n"],
)
def test_any_change_is_refused_with_a_short_reason(status: str) -> None:
    with pytest.raises(DirectLocalRefusal) as exc:
        require_clean_checkout(status)
    assert exc.value.reason == REASON_DIRTY
    assert "network" not in str(exc.value) and "notes" not in str(exc.value)


def test_unreadable_status_is_refused() -> None:
    with pytest.raises(DirectLocalRefusal) as exc:
        require_clean_checkout(None)
    assert exc.value.reason == REASON_UNREADABLE
