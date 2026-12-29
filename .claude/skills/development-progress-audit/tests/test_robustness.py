"""Robustness tests for the development progress audit: timeouts, failed commands, corrupt or oversized input, the
capped cycle log and the exit path of `check`. Fixed clock, temporary folders, mocked subprocess calls. No real Git,
WSL or PowerShell is run, and nothing sleeps.

Run from the repository root:
  python -m unittest discover -s .claude\\skills\\development-progress-audit\\tests -v
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("audit", SKILL / "scripts" / "audit.py")
audit = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(audit)

NOW = datetime(2026, 12, 29, 10, 0, 0)


def completed(returncode: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args="", returncode=returncode, stdout=stdout, stderr=stderr)


def router(routes: list[tuple[str, subprocess.CompletedProcess[str]]]):
    """Fake run_wsl: the first route whose text appears in the command wins. Unknown commands fail the test."""

    def fake(cmd: str) -> subprocess.CompletedProcess[str]:
        for needle, result in routes:
            if needle in cmd:
                return result
        raise AssertionError("unexpected command in test")

    return fake


class RunWslTests(unittest.TestCase):
    def test_timeout_returns_a_failed_result_and_is_not_retried(self) -> None:
        with mock.patch.object(audit.subprocess, "run", side_effect=subprocess.TimeoutExpired("wsl", 120)) as run:
            with mock.patch.object(audit.time, "sleep") as sleep:
                proc = audit.run_wsl("git status")
        self.assertEqual(proc.returncode, audit.TIMEOUT_RETURNCODE)
        self.assertEqual(run.call_count, 1)
        sleep.assert_not_called()

    def test_missing_wsl_returns_a_failed_result(self) -> None:
        with mock.patch.object(audit.subprocess, "run", side_effect=FileNotFoundError("wsl.exe")):
            proc = audit.run_wsl("git status")
        self.assertEqual(proc.returncode, audit.LAUNCH_FAILED_RETURNCODE)

    def test_undecodable_output_returns_a_failed_result(self) -> None:
        with mock.patch.object(audit.subprocess, "run", side_effect=UnicodeDecodeError("utf-8", b"", 0, 1, "bad")):
            proc = audit.run_wsl("git status")
        self.assertEqual(proc.returncode, audit.LAUNCH_FAILED_RETURNCODE)

    def test_non_zero_exit_is_retried_once_then_returned(self) -> None:
        with mock.patch.object(audit.subprocess, "run", return_value=completed(3)) as run:
            with mock.patch.object(audit.time, "sleep") as sleep:
                proc = audit.run_wsl("git status")
        self.assertEqual(proc.returncode, 3)
        self.assertEqual(run.call_count, 2)
        sleep.assert_called_once()

    def test_git_failure_raises_runtime_error_with_a_readable_reason(self) -> None:
        with mock.patch.object(audit, "run_wsl", return_value=audit.subprocess.CompletedProcess("", 128, "", "")):
            with self.assertRaises(RuntimeError) as ctx:
                audit.git("status")
        self.assertIn("exit 128", str(ctx.exception))


class CollectTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = self._tmp.name

    def porcelain(self, path: str) -> str:
        return f"worktree {path}\nbranch refs/heads/agent/dev-01/c4\n"

    def test_failed_branch_diff_is_a_warning_and_the_pass_continues(self) -> None:
        routes = [
            ("worktree list --porcelain", completed(0, self.porcelain(self.folder))),
            ("diff --ignore-cr-at-eol", completed(0, "")),
            ("ls-files --others", completed(0, "")),
            ("log -1 --format=%ct", completed(0, "1767000000")),
            ("diff --name-only main", completed(128)),
        ]
        with mock.patch.object(audit, "run_wsl", side_effect=router(routes)):
            state = audit.collect(NOW)
        self.assertNotIn("agent/dev-01/c4", state["branch_files"])
        self.assertEqual(len(state["warnings"]), 1)
        self.assertIn("changed-file list unavailable", state["warnings"][0])
        self.assertFalse(state["worktrees"][0]["missing"])

    def test_timed_out_read_in_a_live_folder_is_a_warning_not_missing(self) -> None:
        routes = [
            ("worktree list --porcelain", completed(0, self.porcelain(self.folder))),
            ("diff --ignore-cr-at-eol", completed(audit.TIMEOUT_RETURNCODE)),
            ("diff --name-only main", completed(0, "")),
        ]
        with mock.patch.object(audit, "run_wsl", side_effect=router(routes)):
            state = audit.collect(NOW)
        self.assertFalse(state["worktrees"][0]["missing"])
        self.assertTrue(any("git read failed" in w for w in state["warnings"]))

    def test_registered_worktree_with_gone_folder_is_marked_missing(self) -> None:
        gone = os.path.join(self.folder, "gone")
        routes = [
            ("worktree list --porcelain", completed(0, self.porcelain(gone))),
            ("diff --ignore-cr-at-eol", completed(128)),
            ("diff --name-only main", completed(0, "")),
        ]
        with mock.patch.object(audit, "run_wsl", side_effect=router(routes)):
            state = audit.collect(NOW)
        self.assertTrue(state["worktrees"][0]["missing"])

    def test_malformed_numstat_line_is_skipped_not_raised(self) -> None:
        lines = ["this line has no tabs", "1\t0\tapi/app/main.py", "-\t-\tassets/logo.png"]
        with mock.patch.object(audit, "worktree_git", side_effect=[lines, []]):
            dirty = audit.worktree_dirty(self.folder)
        self.assertEqual(dirty, ["api/app/main.py", "assets/logo.png"])


class ProcessListTests(unittest.TestCase):
    def run_with(self, **kwargs) -> object:
        with mock.patch.object(audit.subprocess, "run", **kwargs):
            return audit.tool_processes()

    def test_timeout_gives_an_unknown_process_list(self) -> None:
        self.assertIsNone(self.run_with(side_effect=subprocess.TimeoutExpired("powershell", 120)))

    def test_failed_exit_gives_an_unknown_process_list(self) -> None:
        self.assertIsNone(self.run_with(return_value=completed(1, "")))

    def test_corrupt_output_gives_an_unknown_process_list_without_raising(self) -> None:
        self.assertIsNone(self.run_with(return_value=completed(0, "WARNING: profile {broken")))

    def test_empty_output_means_no_tool_process(self) -> None:
        self.assertEqual(self.run_with(return_value=completed(0, "")), [])

    def test_valid_output_keeps_only_well_formed_entries(self) -> None:
        text = json.dumps([{"name": "node.exe", "elapsed_min": 4.0, "pid": 1}, {"name": 7}, "junk"])
        kept = self.run_with(return_value=completed(0, text))
        self.assertEqual(kept, [{"name": "node.exe", "elapsed_min": 4.0, "pid": 1}])

    def test_process_list_script_has_balanced_braces(self) -> None:
        # A stray "}}" outside an f-string made PowerShell reject the whole probe, which read as "no processes".
        script = audit.process_list_script()
        self.assertEqual(script.count("{"), script.count("}"))
        self.assertNotIn("}}", script)

    def test_unknown_process_list_suppresses_the_idle_alert(self) -> None:
        state = {
            "now": "2026-12-29T10:00:00",
            "worktrees": [{"path": "p", "branch": "agent/dev-01/c4", "dirty_files": [], "minutes_since_commit": 90}],
            "branch_files": {},
            "processes": [],
            "processes_known": False,
            "tasks": [{"id": "T-C4", "owner": "developer-01", "branch": "agent/dev-01/c4", "status": "active"}],
        }
        self.assertEqual(audit.classify(state)["alerts"], [])
        state["processes_known"] = True
        self.assertEqual([a["type"] for a in audit.classify(state)["alerts"]], ["idle"])


class RegistryAndInputTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)

    def test_corrupt_tasks_file_gives_no_tasks_and_a_warning(self) -> None:
        path = self.dir / "tasks.json"
        path.write_text("{not json", encoding="utf-8")
        warnings: list[str] = []
        with mock.patch.object(audit, "TASKS_FILE", path):
            self.assertEqual(audit.load_tasks(warnings), [])
        self.assertEqual(warnings, ["tasks.json unreadable: JSONDecodeError"])

    def test_oversized_file_is_refused_not_loaded(self) -> None:
        path = self.dir / "tasks.json"
        path.write_text(json.dumps([{"id": "T1", "status": "active"}] * 50), encoding="utf-8")
        warnings: list[str] = []
        with mock.patch.object(audit, "MAX_READ_BYTES", 32):
            with mock.patch.object(audit, "TASKS_FILE", path):
                self.assertEqual(audit.load_tasks(warnings), [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("unreadable", warnings[0])

    def test_read_text_bounded_raises_for_a_file_over_the_limit(self) -> None:
        path = self.dir / "big.json"
        path.write_text("x" * 40, encoding="utf-8")
        with mock.patch.object(audit, "MAX_READ_BYTES", 10):
            with self.assertRaises(ValueError):
                audit.read_text_bounded(path)

    def test_non_list_registry_is_refused_with_a_warning(self) -> None:
        path = self.dir / "tasks.json"
        path.write_text(json.dumps({"id": "T1"}), encoding="utf-8")
        warnings: list[str] = []
        with mock.patch.object(audit, "TASKS_FILE", path):
            self.assertEqual(audit.load_tasks(warnings), [])
        self.assertEqual(warnings, ["tasks.json unreadable: not a list"])

    def test_malformed_registry_entries_are_skipped_and_counted(self) -> None:
        path = self.dir / "tasks.json"
        path.write_text(json.dumps([{"id": "T1", "status": "active"}, "junk", {"id": 3}]), encoding="utf-8")
        warnings: list[str] = []
        with mock.patch.object(audit, "TASKS_FILE", path):
            tasks = audit.load_tasks(warnings)
        self.assertEqual([t["id"] for t in tasks], ["T1"])
        self.assertEqual(warnings, ["tasks.json: 2 malformed entries skipped"])

    def test_clean_alert_state_drops_malformed_entries(self) -> None:
        warnings: list[str] = []
        raw = {
            "good|x": {"severity": "low", "last_reported": "2026-12-29T09:00:00"},
            "bad|no-time": {"severity": "low"},
            "bad|not-dict": "junk",
        }
        cleaned = audit.clean_alert_state(raw, warnings)
        self.assertEqual(list(cleaned), ["good|x"])
        self.assertEqual(warnings, ["alert-state.json: 2 malformed entries dropped"])

    def test_clean_alert_state_refuses_a_non_object(self) -> None:
        warnings: list[str] = []
        self.assertEqual(audit.clean_alert_state([1, 2], warnings), {})
        self.assertEqual(warnings, ["alert-state.json unreadable: not an object"])


class RunCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name) / "_monitor"
        patches = [
            mock.patch.object(audit, "MONITOR_DIR", self.dir),
            mock.patch.object(audit, "TASKS_FILE", self.dir / "tasks.json"),
            mock.patch.object(audit, "ALERT_STATE_FILE", self.dir / "alert-state.json"),
            mock.patch.object(audit, "collect", side_effect=self.fake_collect),
            mock.patch.object(audit, "tool_processes", return_value=[]),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def fake_collect(self, now, branches=None):
        self.scopes = getattr(self, "scopes", []) + [branches]
        return {"worktrees": [], "branch_files": {}, "warnings": []}

    def test_registry_scope_cycle_checks_only_registry_branches(self) -> None:
        self.dir.mkdir(parents=True)
        (self.dir / "tasks.json").write_text(
            json.dumps(
                [{"id": "T-C4", "status": "active", "branch": "agent/dev-01/c4"}, {"id": "T-X", "status": "planned"}]
            ),
            encoding="utf-8",
        )
        audit.run_check(NOW, full=False)
        audit.run_check(NOW, full=True)
        self.assertEqual(self.scopes, [{"agent/dev-01/c4"}, None])
        summary = json.loads((self.dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["scope"], "full")

    def test_corrupt_alert_state_does_not_abort_the_pass(self) -> None:
        self.dir.mkdir(parents=True)
        (self.dir / "alert-state.json").write_text("{broken", encoding="utf-8")
        report, warnings = audit.run_check(NOW)
        self.assertEqual(report["checked_at"], "2026-12-29T10:00:00")
        self.assertEqual(warnings, ["alert-state.json unreadable: JSONDecodeError"])
        summary = json.loads((self.dir / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["warnings"], warnings)

    def test_corrupt_tasks_and_unknown_processes_do_not_abort_the_pass(self) -> None:
        self.dir.mkdir(parents=True)
        (self.dir / "tasks.json").write_text("[{", encoding="utf-8")
        with mock.patch.object(audit, "tool_processes", return_value=None):
            report, warnings = audit.run_check(NOW)
        self.assertEqual(report["new_alerts"], [])
        self.assertIn("tasks.json unreadable: JSONDecodeError", warnings)
        self.assertTrue(any("process list unavailable" in w for w in warnings))

    def test_collect_warnings_reach_the_summary(self) -> None:
        note = "branch agent/dev-01/c4: changed-file list unavailable this cycle"
        with mock.patch.object(
            audit,
            "collect",
            side_effect=lambda now, branches=None: {"worktrees": [], "branch_files": {}, "warnings": [note]},
        ):
            _, warnings = audit.run_check(NOW)
        self.assertEqual(warnings, [note])

    def test_check_command_exits_zero_with_corrupt_input(self) -> None:
        self.dir.mkdir(parents=True)
        (self.dir / "tasks.json").write_text("nope", encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = audit.main(["check"])
        self.assertEqual(code, 0)
        self.assertIn("warnings=1", out.getvalue())

    def test_check_command_reports_a_failed_pass_without_a_traceback(self) -> None:
        err = io.StringIO()
        with mock.patch.object(audit, "run_check", side_effect=RuntimeError("git failed (exit 128): worktree")):
            with contextlib.redirect_stderr(err):
                code = audit.main(["check"])
        self.assertEqual(code, 1)
        self.assertIn("check failed: git failed (exit 128): worktree", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())


class CycleLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = Path(self._tmp.name)
        self.path = self.dir / "cycles.log"

    def test_cycle_log_stays_under_its_byte_cap_and_keeps_the_newest_cycle(self) -> None:
        cap = 400
        patches = [
            mock.patch.object(audit, "MONITOR_DIR", self.dir),
            mock.patch.object(audit, "CYCLE_LOG_KEEP", 5),
            mock.patch.object(audit, "CYCLE_LOG_MAX_BYTES", cap),
        ]
        with contextlib.ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            for i in range(60):
                audit.record_cycle(0.0, f"E{i}")
        self.assertLessEqual(self.path.stat().st_size, cap)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines[-1].endswith("error=E59"))
        self.assertFalse(any(line.endswith("error=E0") for line in lines))

    def test_trim_keeps_exactly_the_newest_lines(self) -> None:
        self.path.write_text("".join(f"cycle {n}\n" for n in range(60)), encoding="utf-8")
        audit.trim_cycle_log(self.path, keep=5)
        self.assertEqual(
            self.path.read_text(encoding="utf-8").splitlines(), [f"cycle {n}" for n in range(55, 60)]
        )
        self.assertFalse((self.dir / "cycles.log.tmp").exists())

    def test_small_log_is_not_trimmed(self) -> None:
        with mock.patch.object(audit, "MONITOR_DIR", self.dir), mock.patch.object(audit, "CYCLE_LOG_KEEP", 5):
            for i in range(3):
                audit.record_cycle(0.0, None)
        self.assertEqual(len(self.path.read_text(encoding="utf-8").splitlines()), 3)

    def test_trim_reads_only_a_bounded_tail_of_the_log(self) -> None:
        original = [f"line {n:02d}" for n in range(50)]
        self.path.write_text("\n".join(original) + "\n", encoding="utf-8")
        with mock.patch.object(audit, "CYCLE_LOG_TAIL_BYTES", 60):
            audit.trim_cycle_log(self.path, keep=3)
        self.assertEqual(self.path.read_text(encoding="utf-8").splitlines(), original[-3:])


class CycleTimingTests(unittest.TestCase):
    def test_next_sleep_never_goes_negative(self) -> None:
        self.assertEqual(audit.next_sleep(120, 30), 90.0)
        self.assertEqual(audit.next_sleep(120, 130), 0.0)

    def test_cycle_line_records_the_scope(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with mock.patch.object(audit, "MONITOR_DIR", Path(folder)):
                audit.record_cycle(0.0, None, "registry")
                line = (Path(folder) / "cycles.log").read_text(encoding="utf-8")
        self.assertIn(" ok=True scope=registry ", line)


class ClassifyCommandTests(unittest.TestCase):
    def test_corrupt_state_file_returns_exit_code_two_without_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "state.json"
            bad.write_text("{", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = audit.main(["classify", str(bad)])
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err.getvalue())


if __name__ == "__main__":
    unittest.main()
