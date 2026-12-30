"""T-F13-01, T-F13-03 and T-F7-04 proven inside the real validator image. No simulated worker, no skip:
without Docker or the image these tests fail. They are not part of the default API suite (it has no Docker access).

    python -m pytest -q -p no:cacheprovider validator/tests        (from the repository root, needs pytest and PyYAML)

The fixture is tests/fixtures/hcl/valid-subnet, unchanged. A runaway run adds a comment-only request.tf.
"""

from __future__ import annotations

import hashlib
import re
import shlex
import shutil
from pathlib import Path

import pytest
from sandbox import ROOT, compose_flags, run, shim_options

FIXTURE = ROOT / "tests" / "fixtures" / "hcl" / "valid-subnet"
VALIDATOR = ROOT / "validator"
SOURCE = ("-v", f"{FIXTURE}:/src:ro")

# The same wget reaches a listener on loopback first, so a later failure is the missing network and not the tool.
PROBE = r"""
printf 'HTTP/1.0 200 OK\r\n\r\nloopback-ok' | nc -l -p 8099 >/dev/null 2>&1 &
sleep 1
echo "loopback=$(wget -T 5 -qO- http://127.0.0.1:8099/ 2>&1)"
out=$(wget -T 5 -qO- http://1.1.1.1/ 2>&1); echo "tcp_exit=$?"; echo "tcp=$out"
out=$(wget -T 5 -qO- http://registry.terraform.io/ 2>&1); echo "name_exit=$?"; echo "name=$out"
out=$(nslookup registry.terraform.io 1.1.1.1 2>&1); echo "dns_exit=$?"; echo "dns=$out" | tr '\n' ' '; echo
echo "interfaces=$(ls /sys/class/net | tr '\n' ' ')"
echo "routes=$(tail -n +2 /proc/net/route | wc -l)"
echo "uid=$(id -u)"
echo "caps=$(sed -n 's/^CapEff:[[:space:]]*//p' /proc/self/status)"
echo "no_new_privs=$(sed -n 's/^NoNewPrivs:[[:space:]]*//p' /proc/self/status)"
echo "memory=$(cat /sys/fs/cgroup/memory.max) swap=$(cat /sys/fs/cgroup/memory.swap.max)"
echo "pids=$(cat /sys/fs/cgroup/pids.max)"
if ( : > /usr/local/bin/probe ) 2>/dev/null; then echo "rootfs=writable"; else echo "rootfs=read-only"; fi
"""


@pytest.fixture(scope="module")
def probe() -> dict[str, str]:
    code, out = run("-c", PROBE, options=("--entrypoint", "sh"))
    assert code == 0, out
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def test_image_holds_the_working_tree_scripts_and_lock_file() -> None:
    """A stale image proves nothing about the current validator."""
    files = {
        "/usr/local/bin/sbe-check": "check.sh",
        "/usr/local/bin/sbe-worker": "worker.sh",
        "/opt/validator/terraform.lock.hcl": "terraform.lock.hcl",
    }
    code, out = run(*files, options=("--entrypoint", "sha256sum"))
    assert code == 0, out
    in_image = {path: digest for digest, path in (line.split() for line in out.splitlines())}
    assert in_image == {
        path: hashlib.sha256((VALIDATOR / name).read_bytes()).hexdigest() for path, name in files.items()
    }


def test_run_sh_uses_the_same_sandbox_flags_as_compose() -> None:
    """The proofs below use the compose flags. This makes them valid for validator/run.sh too."""
    text = (VALIDATOR / "run.sh").read_text(encoding="utf-8")
    command = text[text.index("docker run ") : text.index("-e CHECK_TIMEOUT")]
    tokens = shlex.split(re.sub(r"\$\{\w+:-([^}]*)\}", r"\1", command).replace("\\\n", " "))

    def pairs(items: list[str]) -> set[tuple[str, str]]:
        found = set()
        for flag, value in zip(items, [*items[1:], ""], strict=True):
            if flag.startswith("--"):
                found.add((flag, "" if value.startswith("--") else value.removesuffix(":true")))
        return found

    ignored = {"--name", "--rm", "--pull"}
    assert {pair for pair in pairs(tokens) if pair[0] not in ignored} == pairs(compose_flags())


def test_T_F13_01_network_call_from_inside_validator_fails(probe: dict[str, str]) -> None:
    """A real outbound connection and real DNS lookups, attempted from inside, fail because there is no network."""
    assert probe["loopback"] == "loopback-ok"
    assert probe["tcp_exit"] != "0" and "Network unreachable" in probe["tcp"]
    assert probe["name_exit"] != "0" and "bad address" in probe["name"]
    assert probe["dns_exit"] != "0" and "Network unreachable" in probe["dns"]
    assert (probe["interfaces"].split(), probe["routes"]) == (["lo"], "0")


def test_T_F13_01_check_refuses_to_run_with_a_live_network() -> None:
    """If the network flag is lost, sbe-check stops with exit 4 before any tool starts."""
    flags = compose_flags()
    flags[flags.index("--network") + 1] = "bridge"
    code, out = run(flags=flags, options=SOURCE)
    assert code == 4, out
    assert "network interface is up" in out and "== " not in out


def test_sandbox_limits_are_in_force(probe: dict[str, str]) -> None:
    assert (probe["uid"], probe["rootfs"], probe["no_new_privs"]) == ("10001", "read-only", "1")
    assert int(probe["caps"], 16) == 0
    assert probe["memory"] == f"{768 * 1024 * 1024} swap=0"
    assert probe["pids"] == "256"


def test_T_F7_04_init_succeeds_with_network_disabled_using_only_the_mirror() -> None:
    """The real sbe-check passes on the valid fixture; its init installs the provider with no network."""
    code, out = run(options=SOURCE)
    assert code == 0, out
    assert "Installed hashicorp/aws v5.100.0" in out
    for phase in ("fmt", "tflint", "trivy", "init", "validate"):
        assert f"== {phase}: exit 0" in out.splitlines(), out
    assert out.rstrip().endswith("RESULT: PASS")


def test_T_F7_04_init_fails_when_the_provider_is_missing_from_the_mirror() -> None:
    """The init command of check.sh, run twice in one container. Only the mirror folder differs."""
    check = (VALIDATOR / "check.sh").read_text(encoding="utf-8")
    commands = re.findall(r"^if run init (terraform init .+); then$", check, re.MULTILINE)
    assert len(commands) == 1 and "-backend=false" in commands[0] and '-plugin-dir="$MIRROR"' in commands[0]
    script = f"""
    mkdir -p /work/src /tmp/empty && cp /src/*.tf /work/src/ && cd /work/src || exit 9
    for MIRROR in /opt/mirror /tmp/empty; do
      rm -rf .terraform .terraform.lock.hcl
      cp /opt/validator/terraform.lock.hcl .terraform.lock.hcl && chmod 600 .terraform.lock.hcl || exit 9
      echo "## $MIRROR"; {commands[0]}; echo "init_exit=$?"
    done"""
    code, out = run("-c", script, options=("--entrypoint", "sh", *SOURCE))
    assert code == 0, out
    bundled, empty = out.split("## /opt/mirror")[1].split("## /tmp/empty")
    assert "init_exit=0" in bundled and "successfully initialized" in bundled, out
    assert "init_exit=1" in empty and "hashicorp/aws" in empty and "Installed" not in empty, out


def test_T_F7_04_check_refuses_an_empty_mirror() -> None:
    code, out = run(options=(*SOURCE, "--tmpfs", "/opt/mirror"))
    assert code == 3, out
    assert "missing mirror entry: hashicorp/aws 5.100.0" in out and "RESULT: PASS" not in out


@pytest.mark.parametrize(("step", "limit"), [("tflint", 5), ("validate", 30), ("init", 30)])
def test_T_F13_03_runaway_step_killed_at_time_limit(step: str, limit: int, tmp_path: Path) -> None:
    """A real process that overruns CHECK_TIMEOUT is killed, reported as a timeout (exit 124 or more), never a pass.

    tflint is a process that never ends. validate and init are the real terraform, which handles SIGTERM itself.
    """
    source = tmp_path / "src"
    shutil.copytree(FIXTURE, source)
    (source / "request.tf").write_bytes(f"# runaway-{step}\n".encode())
    script = 'sbe-check; echo "check_exit=$?"; echo "runaway=$(cat /tmp/runaway.log)"; echo "## left"; ps -o args'
    options = ("--entrypoint", "sh", "-v", f"{source}:/src:ro", *shim_options(tmp_path / "shims", limit))
    code, out = run("-c", script, options=options)

    assert code == 0, out
    assert "runaway=started" in out, "the runaway process never started"
    left = out.split("## left")[1].splitlines()
    assert not [line for line in left if line.startswith(("sleep", "terraform", "/usr/local/bin/terraform"))], out
    assert "RESULT: PASS" not in out and "check_exit=0" not in out, out
    phase = re.search(rf"^== {step}: exit (\d+)$", out, re.MULTILINE)
    assert phase is not None and int(phase[1]) >= 124, out
