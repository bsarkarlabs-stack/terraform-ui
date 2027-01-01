"""Static contract checks for the offline provider mirror (no Docker, no network).

The before and after rebuild proof runs in Docker on the disposable test project; these checks keep the files that
the proof depends on from drifting apart: the approved manifest, the Dockerfile pin, the compose wiring and the shell
syntax of the scripts.
"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = ROOT / "validator"
MANIFEST = VALIDATOR / "provider-manifest.txt"
AWS_AMD64_SHA256 = "1589a2266af699cbd5d80737a0fe02e54ec9cf2ca54e7e00ac51c7359056f274"
ARCHES = {"linux_amd64", "linux_arm64"}


def manifest_rows() -> list[list[str]]:
    lines = [line.strip() for line in MANIFEST.read_text(encoding="utf-8").splitlines()]
    return [line.split() for line in lines if line and not line.startswith("#")]


def test_manifest_rows_are_complete_and_unique() -> None:
    rows = manifest_rows()
    assert rows, "the approved manifest lists no providers"
    keys = set()
    for row in rows:
        assert len(row) == 4, f"expected source version os_arch sha256, got {row}"
        source, version, arch, sha = row
        assert re.fullmatch(r"[a-z0-9-]+/[a-z0-9-]+", source), source
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), version
        assert arch in ARCHES, arch
        assert re.fullmatch(r"[0-9a-f]{64}", sha), sha
        assert (source, version, arch) not in keys, f"duplicate entry {row}"
        keys.add((source, version, arch))


def test_manifest_lists_only_the_approved_amd64_aws_package_while_arm64_is_deferred() -> None:
    aws = {(row[2]): row[3] for row in manifest_rows() if row[0] == "hashicorp/aws" and row[1] == "5.100.0"}
    assert set(aws) == {"linux_amd64"}


def test_aws_amd64_checksum_matches_the_validator_image_pin() -> None:
    dockerfile = (VALIDATOR / "Dockerfile").read_text(encoding="utf-8")
    aws = {(row[2]): row[3] for row in manifest_rows() if row[0] == "hashicorp/aws" and row[1] == "5.100.0"}
    assert aws["linux_amd64"] == AWS_AMD64_SHA256
    assert f"--checksum=sha256:{AWS_AMD64_SHA256}" in dockerfile


def test_image_ships_the_manifest_and_preparation_script() -> None:
    dockerfile = (VALIDATOR / "Dockerfile").read_text(encoding="utf-8")
    assert "provider-manifest.txt /opt/validator/" in dockerfile
    assert "sbe-prep-mirror.sh /usr/local/bin/sbe-prep-mirror" in dockerfile
    assert "chown 10001:10001 /mirror" in dockerfile


def _compose() -> dict:
    yaml = pytest.importorskip("yaml")
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_prep_runs_automatically_without_a_profile_and_never_restarts() -> None:
    prep = _compose()["services"]["provider-mirror-prep"]
    assert "profiles" not in prep
    assert prep["restart"] == "no"
    assert prep["read_only"] is True
    assert prep["entrypoint"] == ["/usr/local/bin/sbe-prep-mirror"]
    assert prep["networks"] == ["app"], "prep must not join the internal data network"
    assert "environment" not in prep, "prep takes no credentials or settings"


def test_forced_rebuild_is_profile_gated_only() -> None:
    rebuild = _compose()["services"]["provider-mirror-rebuild"]
    assert rebuild["profiles"] == ["provider-rebuild"]
    assert rebuild["entrypoint"] == ["/usr/local/bin/sbe-prep-mirror", "--force"]


def test_validator_reads_the_mirror_read_only_and_never_waits_for_prep() -> None:
    validator = _compose()["services"]["validator"]
    assert validator["network_mode"] == "none"
    assert "provider-mirror:/mirror:ro" in validator["volumes"]
    assert "depends_on" not in validator
    assert validator["environment"]["SBE_PROVIDER_SOURCE"] == "${SBE_PROVIDER_SOURCE:-baked}"


def test_provider_mirror_is_a_named_volume() -> None:
    assert "provider-mirror" in _compose()["volumes"]


def _bash() -> str | None:
    git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
    if git_bash.exists():
        return str(git_bash)
    return shutil.which("bash")


@pytest.mark.parametrize("script", ["check.sh", "sbe-prep-mirror.sh"])
def test_shell_scripts_have_valid_syntax(script: str) -> None:
    bash = _bash()
    if bash is None:
        pytest.skip("no bash on this host")
    result = subprocess.run(
        [bash, "-n", str(VALIDATOR / script)], capture_output=True, text=True, check=False, timeout=60
    )
    assert result.returncode == 0, result.stderr
