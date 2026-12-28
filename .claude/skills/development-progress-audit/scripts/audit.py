#!/usr/bin/env python3
"""Development progress audit for the SBE multi-agent workflow.

Standard library only. Makes no AI calls, edits no project files, stops no process, merges nothing and pushes nothing.

Commands:
  check               one pass: collect git and tool-process state, classify, write work/_monitor/*.json
  watch --every N     run check every N seconds (default 120)
  classify STATE      classify a saved state file and print the result (offline replay, no writes)
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import shlex
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
MONITOR_DIR = REPO / "work" / "_monitor"
TASKS_FILE = MONITOR_DIR / "tasks.json"
ALERT_STATE_FILE = MONITOR_DIR / "alert-state.json"

IDLE_MINUTES = 30
BLOCKED_MINUTES = 20
LONG_RUN_MINUTES = 60
RETRY_LIMIT = 3
COOLDOWN_MINUTES = 30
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
            if observed == "active" and idle is not None and idle > IDLE_MINUTES and not tool_live:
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


def git(args: str) -> list[str]:
    cmd = f"cd {shlex.quote(to_wsl(REPO))} && git {args}"
    proc = subprocess.run(
        ["wsl.exe", "-d", "Ubuntu-24.04", "--", "bash", "-lc", cmd],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git failed with exit {proc.returncode}: {args.split()[0]}")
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
    proc = subprocess.run(
        ["wsl.exe", "-d", "Ubuntu-24.04", "--", "bash", "-lc", cmd],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git failed with exit {proc.returncode} in worktree {name}")
    return proc.stdout.splitlines()


def worktree_dirty(path: str) -> list[str]:
    """Changed and untracked files. Line-ending-only differences are ignored, because Windows checkouts add CRLF."""
    changed = []
    for line in worktree_git(path, "diff --ignore-cr-at-eol --numstat HEAD"):
        added, removed, name = line.split("\t", 2)
        if added != "0" or removed != "0":
            changed.append(name)
    untracked = worktree_git(path, "ls-files --others --exclude-standard")
    return sorted(set(changed) | set(untracked))


def collect(now: datetime) -> dict:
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

    branch_files: dict[str, list[str]] = {}
    for wt in worktrees:
        wt["dirty_files"] = []
        wt["minutes_since_commit"] = None
        wt["missing"] = False
        try:
            wt["dirty_files"] = worktree_dirty(wt["path"])
            stamp = worktree_git(wt["path"], "log -1 --format=%ct")
            if stamp:
                last = datetime.fromtimestamp(int(stamp[0]))
                wt["minutes_since_commit"] = round((now - last).total_seconds() / 60, 1)
        except RuntimeError:
            # Registered in git but the folder is gone: a finding, not a crash.
            wt["missing"] = True
        if wt["branch"] and wt["branch"] != "main":
            branch_files[wt["branch"]] = git(f"diff --name-only main...{shlex.quote(wt['branch'])}")
    return {"worktrees": worktrees, "branch_files": branch_files}


def tool_processes() -> list[dict]:
    names = ",".join(f"'{name}'" for name in TOOL_PROCESSES)
    script = (
        f"Get-CimInstance Win32_Process | Where-Object {{ @({names}) -contains $_.Name }} | "
        "ForEach-Object { [pscustomobject]@{ pid = $_.ProcessId; name = $_.Name; "
        "elapsed_min = [math]::Round(((Get-Date) - $_.CreationDate).TotalMinutes, 1) } } | "
        "ConvertTo-Json -Compress"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=120, check=False
    )
    text = proc.stdout.strip()
    if not text:
        return []
    data = json.loads(text)
    return [data] if isinstance(data, dict) else data


def load_tasks() -> list[dict]:
    if not TASKS_FILE.exists():
        return []
    return json.loads(TASKS_FILE.read_text(encoding="utf-8"))


def run_check(now: datetime | None = None) -> dict:
    now = (now or datetime.now()).replace(microsecond=0)
    MONITOR_DIR.mkdir(parents=True, exist_ok=True)
    tasks = load_tasks()
    state = collect(now)
    state.update({"now": now.isoformat(timespec="seconds"), "tasks": tasks, "processes": tool_processes()})
    result = classify(state)

    open_state = {}
    if ALERT_STATE_FILE.exists():
        open_state = json.loads(ALERT_STATE_FILE.read_text(encoding="utf-8"))
    new, resolved, opened = dedupe(result["alerts"], open_state, now)

    summary = {
        "checked_at": state["now"],
        "tool_processes": result["tool_processes"],
        "tasks": result["tasks"],
        "open_alerts": len(opened),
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
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Development progress audit (no AI calls, read-only).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="one pass")
    watch = sub.add_parser("watch", help="repeat check")
    watch.add_argument("--every", type=int, default=120, help="seconds between checks (default 120)")
    offline = sub.add_parser("classify", help="classify a saved state file, no writes")
    offline.add_argument("state_file")
    args = parser.parse_args(argv)

    if args.cmd == "check":
        r = run_check()
        print(
            f"{r['checked_at']} new={len(r['new_alerts'])} resolved={len(r['resolved'])} "
            f"invoke_auditor={r['invoke_auditor']}"
        )
    elif args.cmd == "watch":
        while True:
            try:
                r = run_check()
                print(f"{r['checked_at']} new={len(r['new_alerts'])} invoke_auditor={r['invoke_auditor']}", flush=True)
            except Exception as exc:  # keep watching; report the error type only
                print(f"check failed: {type(exc).__name__}", flush=True)
            time.sleep(args.every)
    else:
        state = json.loads(Path(args.state_file).read_text(encoding="utf-8"))
        print(json.dumps(classify(state), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
