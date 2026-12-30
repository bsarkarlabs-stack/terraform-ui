"""Stage F context detection and trusted sources (phase 02f, F.6 and F.7).

T-F6-01 to T-F6-03 test app/domain/stack_detection.py. T-F7-01 to T-F7-03 test app/domain/trusted_sources.py.
T-F7-04 asserts the current validator runner and worker contract: network disabled, and
`terraform init -backend=false` from the offline `/opt/mirror` plugin directory only. The unit suite
does not start a validator container; a missing mirror or an init without `-plugin-dir` fails the case.
"""

from __future__ import annotations

from pathlib import Path

from app.domain.stack_detection import RefusalCode, detect_stack
from app.domain.trusted_sources import (
    LOCK_FILE_NAME,
    ModuleCall,
    PinnedProvider,
    ProviderDeclaration,
    RefusalReason,
    check_lock_content,
    check_lock_presence,
    check_module_sources,
    check_providers,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
VALIDATOR = REPO_ROOT / "validator"
AWS_MIRROR_DIR = "registry.terraform.io/hashicorp/aws/5.100.0/linux_amd64"
AWS_PROVIDER_BIN = "terraform-provider-aws_v5.100.0_x5"

UAT_STACK = "stacks/uat/network"
STAGING_STACK = "stacks/staging/app"
PINNED = PinnedProvider(version="5.100.0")

UAT_MAIN = """
terraform {
  backend "s3" {
    key = "state/uat"
  }
}

module "network" {
  source = "../../../modules/network"
}
"""

STAGING_MAIN = """
terraform {
  required_providers {
    aws = {
      source = "hashicorp/aws"
    }
  }
}
"""

MODULE_MAIN = """
resource "aws_vpc" "main" {
  cidr_block = "10.0.0.0/16"
}
"""


def _two_stack_repo() -> tuple[list[str], dict[str, str]]:
    paths = [
        f"{UAT_STACK}/main.tf",
        f"{STAGING_STACK}/main.tf",
        "modules/network/main.tf",
    ]
    texts = {
        f"{UAT_STACK}/main.tf": UAT_MAIN,
        f"{STAGING_STACK}/main.tf": STAGING_MAIN,
        "modules/network/main.tf": MODULE_MAIN,
    }
    return paths, texts


def test_T_F6_01_detection_matches_the_request_stack() -> None:
    paths, texts = _two_stack_repo()

    detection = detect_stack(paths, texts, requested_stack=UAT_STACK)

    assert detection.ok
    assert detection.stack == UAT_STACK
    assert detection.modules == ("modules/network",)


def test_T_F6_02_ambiguous_stack_refused() -> None:
    paths, texts = _two_stack_repo()

    detection = detect_stack(paths, texts)

    assert not detection.ok
    assert detection.stack is None
    assert detection.refusal is not None
    assert detection.refusal.code is RefusalCode.AMBIGUOUS_STACKS


def test_T_F6_03_dependency_outside_repository_refused() -> None:
    texts = {
        f"{UAT_STACK}/main.tf": UAT_MAIN.replace("../../../modules/network", "../../../../outside/network"),
    }

    detection = detect_stack([f"{UAT_STACK}/main.tf"], texts, requested_stack=UAT_STACK)

    assert not detection.ok
    assert detection.refusal is not None
    assert detection.refusal.code is RefusalCode.PATH_ESCAPES_REPOSITORY
    assert detection.refusal.file == f"{UAT_STACK}/main.tf"


def test_T_F7_01_module_source_outside_allowlist_refused() -> None:
    remote = "git::https://example.invalid/modules/network.git"
    calls = [ModuleCall(name="network", stack_dir=UAT_STACK, source=remote)]

    refused = check_module_sources(calls)
    allowed = check_module_sources(calls, allowlist=frozenset({remote}))

    assert [refusal.reason for refusal in refused.refusals] == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]
    assert all(remote not in refusal.subject for refusal in refused.refusals)
    assert allowed.allowed


def test_T_F7_02_missing_lock_file_refused() -> None:
    files = [f"{UAT_STACK}/main.tf"]

    missing = check_lock_presence(files, calls=[])
    present = check_lock_presence([*files, f"{UAT_STACK}/{LOCK_FILE_NAME}"], calls=[])

    assert [refusal.reason for refusal in missing.refusals] == [RefusalReason.LOCK_FILE_MISSING]
    assert missing.refusals[0].subject == UAT_STACK
    assert present.allowed


def test_T_F7_03_provider_version_other_than_pinned_refused() -> None:
    source = "registry.terraform.io/hashicorp/aws"
    range_declaration = ProviderDeclaration(local_name="aws", source=source, version="~> 5.100.0")
    other_declaration = ProviderDeclaration(local_name="aws", source=source, version="5.99.0")
    exact = ProviderDeclaration(local_name="aws", source=source, version="5.100.0")

    refused = check_providers([range_declaration, other_declaration], provider_block_names=["aws"], pinned=PINNED)
    accepted = check_providers([exact], provider_block_names=["aws"], pinned=PINNED)

    assert [refusal.reason for refusal in refused.refusals] == [
        RefusalReason.PROVIDER_VERSION_NOT_PINNED,
        RefusalReason.PROVIDER_VERSION_NOT_PINNED,
    ]
    assert accepted.allowed


def test_T_F7_03_lock_file_with_other_version_refused() -> None:
    lock_text = """
provider "registry.terraform.io/hashicorp/aws" {
  version     = "5.99.0"
  constraints = "~> 5.99"
  hashes = [
    "h1:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
  ]
}
"""

    result = check_lock_content(lock_text, PINNED)

    assert RefusalReason.LOCK_VERSION_MISMATCH in [refusal.reason for refusal in result.refusals]


def _read(path: Path) -> str:
    assert path.is_file(), f"missing {path.relative_to(REPO_ROOT)}"
    return path.read_text(encoding="utf-8")


def _compose_service(compose: str, name: str) -> str:
    lines = compose.splitlines()
    start = next((i for i, line in enumerate(lines) if line == f"  {name}:"), None)
    assert start is not None, f"compose service {name} is missing"
    end = next(
        (i for i, line in enumerate(lines[start + 1 :], start + 1) if line and not line.startswith(" ")),
        len(lines),
    )
    for i in range(start + 1, end):
        if lines[i].startswith("  ") and not lines[i].startswith("    ") and lines[i].rstrip().endswith(":"):
            end = i
            break
    return "\n".join(lines[start:end])


def test_T_F7_04_init_succeeds_with_network_disabled_using_only_the_mirror() -> None:
    """`terraform init -backend=false` runs with the network disabled and uses only the offline mirror."""
    run_sh = _read(VALIDATOR / "run.sh")
    check_sh = _read(VALIDATOR / "check.sh")
    worker_sh = _read(VALIDATOR / "worker.sh")
    dockerfile = _read(VALIDATOR / "Dockerfile")
    compose = _read(REPO_ROOT / "docker-compose.yml")
    validator = _compose_service(compose, "validator")

    assert "--network none" in run_sh
    assert "network_mode: none" in validator
    assert 'CHECK=/usr/local/bin/sbe-check' in worker_sh
    assert '"$CHECK"' in worker_sh
    assert "COPY --chmod=0555 check.sh /usr/local/bin/sbe-check" in dockerfile
    assert "COPY --chmod=0555 worker.sh /usr/local/bin/sbe-worker" in dockerfile

    assert "MIRROR=/opt/mirror" in check_sh
    assert f'PROVIDER="$MIRROR/{AWS_MIRROR_DIR}/{AWS_PROVIDER_BIN}"' in check_sh
    assert '[ -x "$PROVIDER" ] || die 3 "missing mirror entry: hashicorp/aws 5.100.0 linux_amd64"' in check_sh
    assert "network interface is up" in check_sh
    assert "network route present" in check_sh

    init_lines = [line.strip() for line in check_sh.splitlines() if "terraform init" in line]
    assert init_lines == [
        'if run init terraform init -backend=false -input=false -no-color -lockfile=readonly -plugin-dir="$MIRROR"; then'
    ]
    assert "-plugin-dir=" in init_lines[0]
    assert "registry.terraform.io" not in init_lines[0]

    assert f"/out/mirror/{AWS_MIRROR_DIR}" in dockerfile
    assert "COPY --from=fetch /out/ /opt/" in dockerfile
    assert "USER 10001:10001" in dockerfile
