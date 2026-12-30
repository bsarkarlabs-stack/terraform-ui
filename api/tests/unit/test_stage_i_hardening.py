"""Stage I web and container hardening, and lock discipline (SI-8, SI-9).

Covers T-SI-15 to T-SI-18. The T-SI-16 check mirrors scripts/check-image-digests.sh in Python, so it runs on Windows
without a shell or Docker daemon. The only exception is the explicit placeholder in the optional, off-by-default
docker-compose.hashicorp-mcp.yml (D-010). Docker cannot pull it, so it cannot resolve to a mutable image.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from app.domain.iac_static_checks import RULE_LOCK_FILE, ChangedFile, check_stack_files

REPO_ROOT = Path(__file__).resolve().parents[3]
API_DIR = REPO_ROOT / "api"

_DIGEST = re.compile(r"@sha256:[a-f0-9]{64}$")
_FROM = re.compile(r"^\s*FROM\s+(\S+)(?:\s+AS\s+(\S+))?", re.IGNORECASE)
_IMAGE = re.compile(r"^\s*image:\s*(\S+)")
_SKIPPED_EXCLUDED_DIRS = {"node_modules", ".venv", ".git", ".claude", "__pycache__"}


def _repo_files(name_pattern: re.Pattern[str]) -> list[Path]:
    """Files under the repository whose name matches, skipping dependency and VCS folders (pruned during the walk)."""
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [name for name in dirnames if name not in _SKIPPED_EXCLUDED_DIRS]
        found.extend(Path(dirpath, name) for name in filenames if name_pattern.fullmatch(name))
    return found


def test_every_image_reference_is_pinned_by_digest() -> None:
    dockerfiles = _repo_files(re.compile(r"Dockerfile(\..*)?"))
    composefiles = _repo_files(re.compile(r"docker-compose.*\.ya?ml"))
    assert dockerfiles, "no Dockerfile found"
    assert composefiles, "no compose file found"

    refs: list[tuple[str, str]] = []
    for path in dockerfiles:
        aliases: set[str] = set()
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _FROM.match(line)
            if match is None:
                continue
            ref, alias = match.group(1), match.group(2)
            if ref.lower() != "scratch" and ref not in aliases:  # FROM <earlier stage> is not an image
                refs.append((str(path), ref))
            if alias:
                aliases.add(alias)
    for path in composefiles:
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _IMAGE.match(line)
            if match is not None:
                refs.append((str(path), match.group(1)))

    assert refs, "no image references found"
    placeholder = (
        str(REPO_ROOT / "docker-compose.hashicorp-mcp.yml"),
        "hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP",
    )
    untagged = [(where, ref) for where, ref in refs if _DIGEST.search(ref) is None and (where, ref) != placeholder]
    assert untagged == []


@pytest.mark.xfail(strict=True, reason="T-SI-15 not implemented")
def test_content_security_policy_is_set_on_every_web_response() -> None:
    config = (REPO_ROOT / "web" / "next.config.ts").read_text(encoding="utf-8")
    assert "Content-Security-Policy" in config
    assert "frame-ancestors" in config
    assert "Referrer-Policy" in config


def test_lock_file_added_changed_or_deleted_in_a_cursor_diff_is_rejected() -> None:
    stack = "stacks/app"
    lock = f"{stack}/.terraform.lock.hcl"
    added = check_stack_files(stack, [ChangedFile(lock, "# lock added\n")])
    changed = check_stack_files(stack, [ChangedFile(lock, "# lock changed\n")])
    deleted = check_stack_files(stack, [ChangedFile(lock, "")])

    assert [finding.path for finding in added if finding.rule == RULE_LOCK_FILE] == [lock]
    assert [finding.path for finding in changed if finding.rule == RULE_LOCK_FILE] == [lock]
    assert [finding.path for finding in deleted if finding.rule == RULE_LOCK_FILE] == [lock]


def test_python_lock_file_exists_and_the_image_build_installs_from_it() -> None:
    lock_names = ("requirements.lock", "uv.lock")  # format is open (OD-14)
    present = [name for name in lock_names if (API_DIR / name).exists()]
    assert present, "no Python lock file in api/ (SI-9.1)"
    dockerfile = (API_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert any(name in dockerfile for name in present)
    test_dockerfile = (API_DIR / "Dockerfile.test").read_text(encoding="utf-8")
    assert any(name in test_dockerfile for name in present)
    lock_text = (API_DIR / "requirements.lock").read_text(encoding="utf-8")
    assert "--hash=sha256:" in lock_text
    pins = (API_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines()
    for line in pins:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        name = stripped.split("==", 1)[0].split("[", 1)[0].lower().replace("_", "-")
        version = stripped.split("==", 1)[1]
        assert f"{name}=={version}" in lock_text.lower().replace("_", "-")
