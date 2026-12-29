"""Tests for the development progress audit. Fixed clock, fixtures only, no Git, no PowerShell, no sleep.

Run from the repository root:
  api\\.venv\\Scripts\\python.exe -m unittest discover -s .claude\\skills\\development-progress-audit\\tests -v
"""

from __future__ import annotations

import copy
import importlib.util
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"

_spec = importlib.util.spec_from_file_location("audit", SKILL / "scripts" / "audit.py")
audit = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(audit)


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def types(result: dict) -> set[str]:
    return {a["type"] for a in result["alerts"]}


def observed(result: dict, task_id: str) -> str:
    return next(t["observed"] for t in result["tasks"] if t["id"] == task_id)


class ActiveTaskTests(unittest.TestCase):
    def test_active_task_with_recent_commit_and_live_tool_raises_no_alert(self) -> None:
        r = audit.classify(load("active.json"))
        self.assertEqual(r["alerts"], [])
        self.assertEqual(observed(r, "T-C4"), "active")

    def test_long_running_tool_is_low_severity_info_not_a_hang(self) -> None:
        state = load("active.json")
        state["processes"] = [{"pid": 1, "name": "node.exe", "elapsed_min": 90.0}]
        r = audit.classify(state)
        self.assertEqual(types(r), {"long_running"})
        self.assertEqual(r["alerts"][0]["severity"], "low")
        self.assertEqual(observed(r, "T-C4"), "active")


class IdleTaskTests(unittest.TestCase):
    def test_idle_task_without_tool_process_is_flagged(self) -> None:
        r = audit.classify(load("idle.json"))
        self.assertEqual(types(r), {"idle"})
        self.assertEqual(observed(r, "T-C4"), "idle")

    def test_idle_threshold_is_respected(self) -> None:
        state = load("idle.json")
        state["worktrees"][0]["minutes_since_commit"] = audit.IDLE_MINUTES
        self.assertEqual(audit.classify(state)["alerts"], [])


class BlockedTaskTests(unittest.TestCase):
    def test_blocked_task_older_than_threshold_is_flagged(self) -> None:
        r = audit.classify(load("blocked.json"))
        self.assertEqual(types(r), {"blocked"})
        self.assertIn("waiting for owner decision", r["alerts"][0]["evidence"])
        self.assertEqual(observed(r, "T-D2"), "blocked")

    def test_recently_blocked_task_is_not_flagged_yet(self) -> None:
        state = load("blocked.json")
        state["tasks"][0]["blocked_since"] = "2026-12-29T09:55:00"
        self.assertEqual(audit.classify(state)["alerts"], [])


class ConflictingTaskTests(unittest.TestCase):
    def test_same_file_on_two_branches_is_a_file_overlap(self) -> None:
        r = audit.classify(load("conflicting.json"))
        overlaps = [a for a in r["alerts"] if a["type"] == "file_overlap"]
        self.assertEqual([a["subject"] for a in overlaps], ["web/components/NewChangeForm.tsx"])
        self.assertIn("agent/dev-01/c5", overlaps[0]["evidence"])
        self.assertIn("agent/dev-02/d2", overlaps[0]["evidence"])
        self.assertEqual(observed(r, "T-C5"), "conflicting")

    def test_duplicate_topic_on_two_open_tasks_is_flagged(self) -> None:
        state = load("conflicting.json")
        state["tasks"][1]["topic"] = "new-change-form"
        r = audit.classify(state)
        self.assertIn("duplicate_work", types(r))


class CompletedTaskTests(unittest.TestCase):
    def test_completed_clean_task_is_recognised_and_not_alerted(self) -> None:
        r = audit.classify(load("completed.json"))
        self.assertEqual(r["alerts"], [])
        self.assertEqual(observed(r, "T-C4"), "completed")

    def test_completed_task_with_uncommitted_files_is_low_severity(self) -> None:
        state = load("completed.json")
        state["worktrees"][0]["dirty_files"] = ["api/tests/db/extra.py"]
        r = audit.classify(state)
        self.assertEqual(types(r), {"done_but_dirty"})
        self.assertEqual(r["alerts"][0]["severity"], "low")


class ScopeAndDependencyTests(unittest.TestCase):
    def test_out_of_scope_shared_and_unmet_dependency_are_flagged(self) -> None:
        r = audit.classify(load("scope.json"))
        self.assertEqual(types(r), {"scope_deviation", "shared_file_touched", "dependency_unmet"})
        scope = next(a for a in r["alerts"] if a["type"] == "scope_deviation")
        self.assertIn("api/app/routers/requests_api.py", scope["evidence"])
        self.assertEqual(observed(r, "T-C7"), "dependency_unmet")

    def test_shared_file_is_allowed_when_task_says_so(self) -> None:
        state = load("scope.json")
        state["tasks"][1]["shared_ok"] = True
        state["tasks"][1]["allowed"] = ["api/tests/e2e/**", "status.md", "api/app/routers/requests_api.py"]
        state["tasks"][1]["depends_on"] = []
        r = audit.classify(state)
        self.assertEqual(r["alerts"], [])

    def test_repeated_retries_are_flagged(self) -> None:
        state = load("active.json")
        state["tasks"][0]["retries"] = audit.RETRY_LIMIT
        r = audit.classify(state)
        self.assertEqual(types(r), {"repeated_retry"})
        self.assertEqual(observed(r, "T-C4"), "retrying")


class DedupeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 29, 10, 0, 0)
        self.alerts = audit.classify(load("idle.json"))["alerts"]

    def test_alert_is_reported_once_then_suppressed_within_cooldown(self) -> None:
        new, resolved, opened = audit.dedupe(self.alerts, {}, self.now)
        self.assertEqual(len(new), 1)
        again, _, _ = audit.dedupe(self.alerts, opened, self.now + timedelta(minutes=5))
        self.assertEqual(again, [])

    def test_alert_is_reported_again_after_cooldown(self) -> None:
        _, _, opened = audit.dedupe(self.alerts, {}, self.now)
        later, _, _ = audit.dedupe(self.alerts, opened, self.now + timedelta(minutes=audit.COOLDOWN_MINUTES))
        self.assertEqual(len(later), 1)

    def test_severity_change_is_reported_immediately(self) -> None:
        _, _, opened = audit.dedupe(self.alerts, {}, self.now)
        raised = copy.deepcopy(self.alerts)
        raised[0]["severity"] = "high"
        again, _, _ = audit.dedupe(raised, opened, self.now + timedelta(minutes=1))
        self.assertEqual(len(again), 1)

    def test_resolved_alert_is_reported_once_and_can_reopen(self) -> None:
        _, _, opened = audit.dedupe(self.alerts, {}, self.now)
        _, resolved, opened = audit.dedupe([], opened, self.now + timedelta(minutes=2))
        self.assertEqual(resolved, [self.alerts[0]["key"]])
        self.assertEqual(opened, {})
        reopened, _, _ = audit.dedupe(self.alerts, opened, self.now + timedelta(minutes=3))
        self.assertEqual(len(reopened), 1)


class WorktreeTests(unittest.TestCase):
    def test_registered_worktree_with_missing_folder_is_a_low_finding(self) -> None:
        state = load("active.json")
        state["worktrees"][0]["missing"] = True
        state["worktrees"][0]["dirty_files"] = []
        r = audit.classify(state)
        self.assertIn("worktree_prunable", types(r))
        self.assertEqual(next(a for a in r["alerts"] if a["type"] == "worktree_prunable")["severity"], "low")


class ToWslTests(unittest.TestCase):
    def test_windows_path_becomes_wsl_path(self) -> None:
        self.assertEqual(audit.to_wsl("D:/github/terraform-ui"), "/mnt/d/github/terraform-ui")

    def test_wsl_path_is_unchanged(self) -> None:
        self.assertEqual(audit.to_wsl("/mnt/d/github"), "/mnt/d/github")


class RegistryScopeTests(unittest.TestCase):
    def test_registry_branches_skip_tasks_without_a_branch(self) -> None:
        tasks = [{"id": "A", "branch": "feat/a"}, {"id": "B", "branch": None}, {"id": "C", "branch": "feat/c"}]
        self.assertEqual(audit.registry_branches(tasks), {"feat/a", "feat/c"})

    def test_registry_branches_are_empty_without_a_registry(self) -> None:
        self.assertEqual(audit.registry_branches([]), set())

    def test_next_sleep_fills_the_rest_of_the_interval(self) -> None:
        self.assertEqual(audit.next_sleep(240, 60), 180)

    def test_next_sleep_never_goes_negative_for_a_slow_cycle(self) -> None:
        self.assertEqual(audit.next_sleep(240, 900), 0.0)


if __name__ == "__main__":
    unittest.main()
