#!/usr/bin/env python3
"""Development progress audit for the SBE multi-agent workflow.

Standard library only. Makes no AI calls, edits no project files, stops no process, merges nothing and pushes nothing.

Commands:
  check               one pass: collect git and tool-process state, classify, write work/_monitor/*.json
  watch --every N     run check every N seconds (default 120). Between full scans, each cycle checks only the worktrees
                      named in the task registry; a full scan of every worktree runs every FULL_SCAN_MINUTES.
  classify STATE      classify a saved state file and print the result (offline replay, no writes)
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

# WSL git cannot read a worktree whose .git file points at a Windows path, so the watcher runs against the main
# checkout (a real .git directory). SBE_AUDIT_REPO selects that checkout; the default is the folder this script sits in.
REPO = Path(os.environ.get("SBE_AUDIT_REPO") or Path(__file__).resolve().parents[4])
MONITOR_DIR = REPO / "work" / "_monitor"
TASKS_FILE = MONITOR_DIR / "tasks.json"
ALERT_STATE_FILE = MONITOR_DIR / "alert-state.json"

IDLE_MINUTES = 30
BLOCKED_MINUTES = 20
LONG_RUN_MINUTES = 60
RETRY_LIMIT = 3
COOLDOWN_MINUTES = 30
FULL_SCAN_MINUTES = 30  # between full scans, watch checks only the worktrees named in the task registry
WSL_TIMEOUT_SECONDS = 120
PROCESS_TIMEOUT_SECONDS = 120
MAX_READ_BYTES = 1024 * 1024  # every file this script reads is capped at this size
CYCLE_LOG_KEEP = 2000  # cycles.log keeps only its newest lines
CYCLE_LOG_MAX_BYTES = 256 * 1024  # trim cycles.log once it grows past this size
CYCLE_LOG_TAIL_BYTES = 1024 * 1024  # a trim reads at most this many bytes from the end of the log
TIMEOUT_RETURNCODE = -9  # synthetic exit code for a subprocess that timed out
LAUNCH_FAILED_RETURNCODE = -1  # synthetic exit code for a command that could not be started or decoded
TOOL_PROCESSES = ["node.exe", "python.exe", "docker.exe", "com.docker.cli.exe"]
SHARED_PATTERNS = [
    "status.md",
    "docs/decisions.md",
    "CLAUDE.md",
    ".claude/tasks/*",
    "api/migrations/*",
    "api/requirements*.txt",
    "web/package.json",
    "web/package-lock.json",
]


def minutes_since(now: datetime, iso: str) -> float:
    return (now - datetime.fromisoformat(iso)).total_seconds() / 60


def read_text_bounded(path: Path) -> str:
    """Read at most MAX_READ_BYTES. A larger file raises ValueError instead of being loaded whole."""
    with path.open("rb") as handle:
        data = handle.read(MAX_READ_BYTES + 1)
    if len(data) > MAX_READ_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_READ_BYTES} bytes")
    return data.decode("utf-8")


def load_json_file(path: Path, warnings: list[str]) -> object | None:
    """Parse one monitor JSON file. A missing file returns None silently. Oversized or corrupt input adds a warning
    that names only the file and the error type, and returns None. It never raises."""
    if not path.exists():
        return None
    try:
        return json.loads(read_text_bounded(path))
    except (OSError, ValueError, RecursionError) as exc:
        warnings.append(f"{path.name} unreadable: {type(exc).__name__}")
        return None


def is_shared(path: str) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in SHARED_PATTERNS)


def in_scope(path: str, allowed: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pattern) for pattern in allowed)


def classify(state: dict) -> dict:
    """Pure function: turns one state snapshot into alerts and a compact per-task status. No I/O."""
    now = datetime.fromisoformat(state["now"])
    tasks = state.get("tasks", [])
    worktrees = {w["branch"]: w for w in state.get("worktrees", []) if w.get("branch")}
    branch_files = state.get("branch_files", {})
    procs = state.get("processes", [])
    tool_live = bool(procs)
    status = {t["id"]: t["status"] for t in tasks}
    alerts: list[dict] = []

    def add(kind: str, subject: str, severity: str, evidence: str) -> None:
        alerts.append(
            {"key": f"{kind}|{subject}", "type": kind, "subject": subject, "severity": severity, "evidence": evidence}
        )

    owners: dict[str, list[str]] = {}
    for branch, files in branch_files.items():
        for path in files:
            owners.setdefault(path, []).append(branch)
    overlap_branches: set[str] = set()
    for path in sorted(owners):
        if len(owners[path]) > 1:
            overlap_branches.update(owners[path])
            add("file_overlap", path, "high", "changed on " + ", ".join(sorted(owners[path])))

    topics: dict[str, list[str]] = {}
    for t in tasks:
        if t["status"] != "done" and t.get("topic"):
            topics.setdefault(t["topic"], []).append(t["id"])
    for topic, ids in sorted(topics.items()):
        if len(ids) > 1:
            add("duplicate_work", topic, "high", "open tasks " + ", ".join(sorted(ids)))

    for p in procs:
        if p["elapsed_min"] > LONG_RUN_MINUTES:
            add(
                "long_running",
                p["name"],
                "low",
                f"{p['elapsed_min']} min alive; a build or suite may be normal, check the step before acting",
            )
    for w in worktrees.values():
        if w.get("prunable") or w.get("missing"):
            add("worktree_prunable", w["branch"], "low", "worktree folder missing; branch still exists")

    summary = []
    for t in tasks:
        tid = t["id"]
        branch = t.get("branch")
        wt = worktrees.get(branch, {}) if branch else {}
        files = branch_files.get(branch, []) if branch else []
        dirty = wt.get("dirty_files", [])
        idle = wt.get("minutes_since_commit")
        observed = t["status"]

        if t["status"] == "done":
            if dirty:
                add("done_but_dirty", tid, "low", f"{len(dirty)} uncommitted files on {branch}")
            observed = "completed"
        else:
            out_of_scope = [f for f in files if not in_scope(f, t.get("allowed", []))]
            if out_of_scope:
                add("scope_deviation", tid, "high", "outside allowed files: " + ", ".join(out_of_scope[:5]))
                observed = "scope_deviation"
            shared = [] if t.get("shared_ok") else [f for f in files if is_shared(f)]
            if shared:
                add("shared_file_touched", tid, "high", "shared file without assignment: " + ", ".join(shared[:5]))
            unmet = [d for d in t.get("depends_on", []) if status.get(d) != "done"]
            if unmet and t["status"] == "active":
                add("dependency_unmet", tid, "high", "started before " + ", ".join(unmet))
                observed = "dependency_unmet"
            if t.get("retries", 0) >= RETRY_LIMIT:
                add("repeated_retry", tid, "high", f"{t['retries']} retries recorded")
                observed = "retrying"
            if t["status"] == "blocked":
                since = t.get("blocked_since")
                if since and minutes_since(now, since) > BLOCKED_MINUTES:
                    waited = round(minutes_since(now, since))
                    add("blocked", tid, "high", f"blocked for {waited} min: {t.get('blocked_reason', 'no reason recorded')}")
                observed = "blocked"
            if observed == "active" and branch in overlap_branches:
                observed = "conflicting"
            # An unknown process list (processes_known false) never counts as "no tool process alive".
        processes_known = state.get("processes_known", True)
        if observed == "active" and idle is not None and idle > IDLE_MINUTES and processes_known and not tool_live:
                add("idle", tid, "medium", f"no commit for {idle} min and no tool process alive")
                observed = "idle"

        summary.append(
            {
                "id": tid,
                "owner": t.get("owner"),
                "observed": observed,
                "minutes_since_commit": idle,
                "dirty_files": len(dirty),
            }
        )

    return {"alerts": alerts, "tasks": summary, "tool_processes": len(procs)}


def dedupe(alerts: list[dict], open_state: dict, now: datetime) -> tuple[list[dict], list[str], dict]:
    """Report an alert once, then only after the cooldown or when its severity changes. Report resolved keys once."""
    current = {a["key"]: a for a in alerts}
    opened = {k: dict(v) for k, v in open_state.items()}
    new: list[dict] = []
    for key, alert in current.items():
        prev = opened.get(key)
        due = (
            prev is None
            or prev["severity"] != alert["severity"]
            or minutes_since(now, prev["last_reported"]) >= COOLDOWN_MINUTES
        )
        if due:
            new.append(alert)
            opened[key] = {"last_reported": now.isoformat(timespec="seconds"), "severity": alert["severity"]}
    resolved = sorted(k for k in opened if k not in current)
    for key in resolved:
        del opened[key]
    return new, resolved, opened


def to_wsl(path: str | Path) -> str:
    text = str(path).replace("\\", "/")
    if len(text) > 2 and text[1] == ":" and text[2] == "/":
        return f"/mnt/{text[0].lower()}{text[2:]}"
    return text


def run_wsl(cmd: str) -> subprocess.CompletedProcess[str]:
    """Run one bash command in WSL. A non-zero exit is retried once after a short pause. A timeout, a missing
    wsl.exe or undecodable output is returned as a failed result, never raised, and is not retried."""
    proc: subprocess.CompletedProcess[str] = subprocess.CompletedProcess(cmd, LAUNCH_FAILED_RETURNCODE, "", "")
    for attempt in range(2):
        try:
            proc = subprocess.run(
                ["wsl.exe", "-d", "Ubuntu-24.04", "--", "bash", "-lc", cmd],
                capture_output=True,
                text=True,
                timeout=WSL_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return subprocess.CompletedProcess(cmd, TIMEOUT_RETURNCODE, "", "timeout")
        except (OSError, ValueError):
            return subprocess.CompletedProcess(cmd, LAUNCH_FAILED_RETURNCODE, "", "launch failed")
        if proc.returncode == 0:
            break
        if attempt == 0:
            time.sleep(5)
    return proc


def failure_reason(returncode: int) -> str:
    if returncode == TIMEOUT_RETURNCODE:
        return "timed out"
    if returncode == LAUNCH_FAILED_RETURNCODE:
        return "could not run"
    return f"exit {returncode}"


def git(args: str) -> list[str]:
    cmd = f"cd {shlex.quote(to_wsl(REPO))} && git {args}"
    proc = run_wsl(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"git failed ({failure_reason(proc.returncode)}): {args.split()[0]}")
    return proc.stdout.splitlines()


def worktree_git(path: str, args: str) -> list[str]:
    """Run git for one worktree through its own metadata directory.

    Worktrees created from Windows carry a Windows gitdir path in their .git file, which WSL git cannot follow.
    Pointing --git-dir at the main repository's .git/worktrees/<name> avoids that. The main worktree uses plain git.
    """
    if to_wsl(path).rstrip("/") == to_wsl(REPO).rstrip("/"):
        return git(args)
    name = Path(path).name
    meta = f"{to_wsl(REPO)}/.git/worktrees/{name}"
    cmd = f"git --git-dir={shlex.quote(meta)} --work-tree={shlex.quote(to_wsl(path))} {args}"
    proc = run_wsl(cmd)
    if proc.returncode != 0:
        raise RuntimeError(f"git failed ({failure_reason(proc.returncode)}) in worktree {name}")
    return proc.stdout.splitlines()


def worktree_dirty(path: str) -> list[str]:
    """Changed and untracked files. Line-ending-only differences are ignored, because Windows checkouts add CRLF.
    A numstat line that does not have the expected three fields is skipped, not raised."""
    changed = []
    for line in worktree_git(path, "diff --ignore-cr-at-eol --numstat HEAD"):
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        added, removed, name = parts
        if added != "0" or removed != "0":
            changed.append(name)
    untracked = worktree_git(path, "ls-files --others --exclude-standard")
    return sorted(set(changed) | set(untracked))


def last_commit_minutes(path: str, now: datetime) -> float | None:
    stamp = worktree_git(path, "log -1 --format=%ct")
    if not stamp:
        return None
    last = datetime.fromtimestamp(int(stamp[0]))
    return round((now - last).total_seconds() / 60, 1)


def registry_branches(tasks: list[dict]) -> set[str]:
    """Branches named in the task registry. A registry-scope cycle checks only these worktrees."""
    return {t["branch"] for t in tasks if t.get("branch")}


def next_sleep(every: float, elapsed: float) -> float:
    """Seconds to wait so that cycles start every `every` seconds. Never negative."""
    return max(0.0, every - elapsed)


def collect(now: datetime, branches: set[str] | None = None) -> dict:
    warnings: list[str] = []
    worktrees: list[dict] = []
    current: dict | None = None
    for line in git("worktree list --porcelain"):
        if line.startswith("worktree "):
            current = {"path": line[len("worktree ") :], "branch": None, "prunable": False}
            worktrees.append(current)
        elif current is not None and line.startswith("branch refs/heads/"):
            current["branch"] = line[len("branch refs/heads/") :]
        elif current is not None and line.startswith("prunable"):
            current["prunable"] = True

    if branches is not None:
        worktrees = [wt for wt in worktrees if wt["branch"] in branches]

    warnings: list[str] = []
    branch_files: dict[str, list[str]] = {}
    for wt in worktrees:
        wt["dirty_files"] = []
        wt["minutes_since_commit"] = None
        wt["missing"] = False
        try:
            wt["dirty_files"] = worktree_dirty(wt["path"])
            wt["minutes_since_commit"] = last_commit_minutes(wt["path"], now)
        except (RuntimeError, ValueError):
            # A folder that is gone is a finding. A git failure in a folder that still exists (for example a
            # timeout) is only a warning, so a slow WSL call never reports a live worktree as missing.
            if Path(wt["path"]).exists():
                warnings.append(f"worktree {Path(wt['path']).name}: git read failed, state not refreshed")
            else:
                wt["missing"] = True
        if wt["branch"] and wt["branch"] != "main":
            try:
                branch_files[wt["branch"]] = git(f"diff --name-only main...{shlex.quote(wt['branch'])}")
            except RuntimeError:
                warnings.append(f"branch {wt['branch']}: changed-file list unavailable this cycle")
    for wt in worktrees:
        # WSL cannot follow Windows gitdir paths, so git can report a live worktree as prunable. The folder on
        # Windows is the real test: only a registered worktree whose folder is gone is prunable.
        if wt["prunable"] and Path(wt["path"]).exists():
            wt["prunable"] = False
    return {"worktrees": worktrees, "branch_files": branch_files, "warnings": warnings}


def process_list_script() -> str:
    """PowerShell that lists this project's tool processes as compact JSON. Only the repository folder or a compose
    project (sbe-*) in the command line selects a process. Only names and elapsed minutes are returned."""
    names = ",".join(f"'{name}'" for name in TOOL_PROCESSES)
    return (
        f"Get-CimInstance Win32_Process | Where-Object {{ @({names}) -contains $_.Name -and "
        "($_.CommandLine -match 'terraform-ui' -or $_.CommandLine -match 'sbe-') } | "
        "ForEach-Object { [pscustomobject]@{ pid = $_.ProcessId; name = $_.Name; "
        "elapsed_min = [math]::Round(((Get-Date) - $_.CreationDate).TotalMinutes, 1) } } | "
        "ConvertTo-Json -Compress"
    )


def tool_processes() -> list[dict] | None:
    """Tool processes of this project. Returns None when the list cannot be read (timeout, failed exit, output that
    is not JSON). None is never read as "no processes": the caller then suppresses idle alerts for the cycle."""
    script = process_list_script()
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", script],
            capture_output=True,
            text=True,
            timeout=PROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None
    if proc.returncode != 0:
        return None
    text = proc.stdout.strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return None
    return [
        p
        for p in data
        if isinstance(p, dict) and isinstance(p.get("name"), str) and isinstance(p.get("elapsed_min"), (int, float))
    ]


def load_tasks(warnings: list[str] | None = None) -> list[dict]:
    """Task registry entries. Missing input gives no tasks. Corrupt, oversized or non-list input gives no tasks and a
    warning. Malformed entries are skipped with a count in the warnings. Never raises."""
    sink: list[str] = [] if warnings is None else warnings
    if not TASKS_FILE.exists():
        return []
    data = load_json_file(TASKS_FILE, sink)
    if data is None:
        return []
    if not isinstance(data, list):
        sink.append("tasks.json unreadable: not a list")
        return []
    tasks = [
        t for t in data if isinstance(t, dict) and isinstance(t.get("id"), str) and isinstance(t.get("status"), str)
    ]
    if len(tasks) != len(data):
        sink.append(f"tasks.json: {len(data) - len(tasks)} malformed entries skipped")
    return tasks


def clean_alert_state(raw: object | None, warnings: list[str]) -> dict:
    """Keep only well-formed open-alert entries. A malformed entry is dropped, so its alert is reported again."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        warnings.append("alert-state.json unreadable: not an object")
        return {}
    clean: dict = {}
    dropped = 0
    for key, value in raw.items():
        if (
            isinstance(value, dict)
            and isinstance(value.get("severity"), str)
            and _iso_ok(value.get("last_reported"))
        ):
            clean[key] = value
        else:
            dropped += 1
    if dropped:
        warnings.append(f"alert-state.json: {dropped} malformed entries dropped")
    return clean


def _iso_ok(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def run_check(now: datetime | None = None, full: bool = True) -> tuple[dict, list[str]]:
    """One pass. Returns (alerts report, warnings). Unreadable input, a timed-out command or an unknown process list
    adds a warning and the pass still completes. Only a failed git call for the worktree list raises."""
    now = (now or datetime.now()).replace(microsecond=0)
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    tasks = load_tasks(warnings)
    state = collect(now, None if full else registry_branches(tasks))
    warnings.extend(state.pop("warnings", []))
    procs = tool_processes()
    if procs is None:
        warnings.append("tool process list unavailable this cycle; idle alerts suppressed")
    state.update(
        {
            "now": now.isoformat(timespec="seconds"),
            "tasks": tasks,
            "processes": procs or [],
            "processes_known": procs is not None,
        }
    )
    result = classify(state)

    open_state = clean_alert_state(load_json_file(ALERT_STATE_FILE, warnings), warnings)
    new, resolved, opened = dedupe(result["alerts"], open_state, now)

    summary = {
        "checked_at": state["now"],
        "scope": "full" if full else "registry",
        "tool_processes": result["tool_processes"],
        "tasks": result["tasks"],
        "open_alerts": len(opened),
        "warnings": warnings,
    }
    report = {
        "checked_at": state["now"],
        "invoke_auditor": bool(new),
        "new_alerts": new,
        "resolved": resolved,
    }
    (MONITOR_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (MONITOR_DIR / "alerts.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    ALERT_STATE_FILE.write_text(json.dumps(opened, indent=2), encoding="utf-8")
    return report, warnings


def record_cycle(started: float, error: str | None, scope: str = "full") -> None:
    """Append one line per cycle to work/_monitor/cycles.log, so missed or failed cycles are visible. The log is
    capped: once it passes CYCLE_LOG_MAX_BYTES it is trimmed to its newest CYCLE_LOG_KEEP lines."""
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    seconds = round(time.time() - started, 1)
    line = (
        f"{datetime.now():%Y-%m-%dT%H:%M:%S} ok={error is None} scope={scope} seconds={seconds} "
        f"error={error or '-'}\n"
    )
    path = MONITOR_DIR / "cycles.log"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    if path.stat().st_size > CYCLE_LOG_MAX_BYTES:
        trim_cycle_log(path)


def trim_cycle_log(path: Path, keep: int | None = None) -> None:
    """Keep the newest `keep` lines (default CYCLE_LOG_KEEP). Reads at most CYCLE_LOG_TAIL_BYTES from the end."""
    keep = CYCLE_LOG_KEEP if keep is None else keep
    size = path.stat().st_size
    start = max(0, size - CYCLE_LOG_TAIL_BYTES)
    with path.open("rb") as handle:
        handle.seek(start)
        data = handle.read()
    # Work on raw bytes: a text-mode write on Windows would turn each CRLF into CRCRLF and the log would grow.
    lines = data.splitlines(keepends=True)
    if start > 0 and lines:
        lines = lines[1:]  # the first line may begin inside the bytes that were skipped
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(b"".join(lines[-keep:]))
    os.replace(tmp, path)


def render_dashboard(next_at: datetime, error: str | None) -> str:
    """Plain-text view of the last completed cycle. Reads the monitor's own files; makes no calls."""
    summary = json.loads(read_text_bounded(MONITOR_DIR / "summary.json"))
    alerts = json.loads(read_text_bounded(MONITOR_DIR / "alerts.json"))
    started = {t["id"]: t.get("started") for t in load_tasks()}
    now = datetime.now()
    lines = [f"SBE progress monitor | last check {summary['checked_at']} | next refresh {next_at:%H:%M:%S} | no AI calls"]
    if error:
        lines.append(f"LAST CYCLE FAILED: {error} (the previous results below are older)")
    if summary.get("warnings"):
        lines.append(f"input warnings: {len(summary['warnings'])} (see summary.json)")
    lines += ["", f"{'task':<14}{'owner':<14}{'status':<18}{'elapsed':<12}{'last commit':<14}{'uncommitted':<12}"]
    for task in summary["tasks"]:
        elapsed = "-"
        if started.get(task["id"]):
            elapsed = f"{round((now - datetime.fromisoformat(started[task['id']])).total_seconds() / 60)} min"
        commit = "-" if task["minutes_since_commit"] is None else f"{round(task['minutes_since_commit'])} min ago"
        lines.append(
            f"{task['id']:<14}{task['owner']:<14}{task['observed']:<18}{elapsed:<12}{commit:<14}{task['dirty_files']:<12}"
        )
    lines += ["", f"tool processes running: {summary['tool_processes']} | open alerts: {summary['open_alerts']}"]
    lines.append("new alerts this cycle:")
    if not alerts["new_alerts"]:
        lines.append("  none")
    for alert in alerts["new_alerts"]:
        lines.append(f"  [{alert['severity']}] {alert['type']} {alert['subject']}: {alert['evidence']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Development progress audit (no AI calls, read-only).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="one pass")
    for name, text in (("watch", "repeat check, log each cycle"), ("dashboard", "repeat check, print a live view")):
        cycle = sub.add_parser(name, help=text)
        cycle.add_argument("--every", type=int, default=120, help="seconds between checks (default 120)")
    offline = sub.add_parser("classify", help="classify a saved state file, no writes")
    offline.add_argument("state_file")
    args = parser.parse_args(argv)

    if args.cmd == "check":
        try:
            r, warnings = run_check()
        except (RuntimeError, OSError, ValueError) as exc:
            # The pass could not start (for example WSL git failed for the worktree list). Report it, do not trace.
            detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            print(f"check failed: {detail}", file=sys.stderr)
            return 1
        print(
            f"{r['checked_at']} new={len(r['new_alerts'])} resolved={len(r['resolved'])} "
            f"invoke_auditor={r['invoke_auditor']} warnings={len(warnings)}"
        )
    elif args.cmd in ("watch", "dashboard"):
        last_full: datetime | None = None
        while True:
            started = time.time()
            now = datetime.now()
            full = last_full is None or now - last_full >= timedelta(minutes=FULL_SCAN_MINUTES)
            error: str | None = None
            try:
                run_check(full=full)
                if full:
                    last_full = now
            except Exception as exc:  # keep running; record the error type only
                error = type(exc).__name__
            record_cycle(started, error, "full" if full else "registry")
            sleep_for = next_sleep(args.every, time.time() - started)
            if args.cmd == "dashboard":
                if sys.platform == "win32":
                    os.system("cls")  # noqa: S605, S607 - fixed command, clears the console only
                next_at = datetime.now() + timedelta(seconds=sleep_for)
                try:
                    print(render_dashboard(next_at, error), flush=True)
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    print(f"dashboard unavailable: {type(exc).__name__}", flush=True)
            else:
                print(f"cycle ok={error is None} error={error or '-'}", flush=True)
            time.sleep(sleep_for)
    else:
        state = load_json_file(Path(args.state_file), [])
        if not isinstance(state, dict):
            print("classify: state file unreadable or not an object", file=sys.stderr)
            return 2
        try:
            result = classify(state)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            print(f"classify: state file is missing or has invalid fields ({type(exc).__name__})", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
