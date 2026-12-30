"""Stage E.21 checks for the official HashiCorp Terraform MCP config. File-only: no docker, no image pull, no network.

T-E21-01 compose file parses; registry toolset only; HCP Terraform operations off; image pinned or placeholder.
T-E21-02 .cursor/mcp.json holds only env references, no literal secret; per D-010 it has no terraform entry.
T-E21-03 the Cursor rule file states the no-upgrade, no-HCP and lock-file rules.
T-E21-04 the version-constraint rule rejects a fixture diff that changes required_providers or the lock file. This is
         a test-local model of the rule. The product validator is Stage F.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]  # PyYAML is pinned; types-PyYAML is not a project dependency

REPO = Path(__file__).resolve().parents[3]
COMPOSE = REPO / "docker-compose.hashicorp-mcp.yml"
MCP_JSON = REPO / ".cursor" / "mcp.json"
RULE = REPO / ".cursor" / "rules" / "hashicorp-terraform-mcp.mdc"
OWNED_NEW_FILES = [
    COMPOSE,
    RULE,
    REPO / "docs" / "design" / "hashicorp-terraform-mcp.md",
    REPO / "scripts" / "check-hashicorp-mcp.sh",
    MCP_JSON,
]
PLACEHOLDER_IMAGE = "hashicorp/terraform-mcp-server@sha256:PLACEHOLDER-PIN-DIGEST-IN-STAGE-E-SETUP"
PINNED_IMAGE = re.compile(r"hashicorp/terraform-mcp-server@sha256:[0-9a-f]{64}")
ENV_REFERENCE = re.compile(r"^Bearer \$\{env:[A-Z][A-Z0-9_]*\}$")
SECRET_SHAPES = [
    re.compile(r"\b\d{12}\b"),  # 12-digit account ID shape
    re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS access key ID shape
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),  # GitHub token shape
]


def _load_compose() -> dict[str, Any]:
    data = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _terraform_service() -> dict[str, Any]:
    service = _load_compose()["services"]["terraform-mcp"]
    assert isinstance(service, dict)
    return service


# T-E21-01 -------------------------------------------------------------------------------------------------------------


def test_t_e21_01_compose_parses_with_one_terraform_service() -> None:
    services = _load_compose()["services"]
    assert list(services) == ["terraform-mcp"]


def test_t_e21_01_toolsets_registry_only() -> None:
    command = [str(part) for part in _terraform_service()["command"]]
    assert command == ["--toolsets", "registry"]


def test_t_e21_01_hcp_terraform_operations_disabled() -> None:
    service = _terraform_service()
    assert "environment" not in service, "no environment block: no TFE_TOKEN, no ENABLE_TF_OPERATIONS"
    assert not any(key.startswith("TFE_") for key in service), "no TFE_* key in the service"
    text = COMPOSE.read_text(encoding="utf-8")
    assert not re.search(r"ENABLE_TF_OPERATIONS\s*[:=]\s*['\"]?(1|true|yes|on)", text, re.IGNORECASE)


def test_t_e21_01_no_ports_and_hardened() -> None:
    service = _terraform_service()
    assert "ports" not in service
    assert service["read_only"] is True
    assert service["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in service["security_opt"]


def test_t_e21_01_image_is_placeholder_or_digest_never_latest() -> None:
    image = _terraform_service()["image"]
    assert ":latest" not in image
    assert image == PLACEHOLDER_IMAGE or PINNED_IMAGE.fullmatch(image), "image must be a digest or the placeholder"


# T-E21-02 -------------------------------------------------------------------------------------------------------------


def _mcp_servers() -> dict[str, Any]:
    data = json.loads(MCP_JSON.read_text(encoding="utf-8"))
    servers = data["mcpServers"]
    assert isinstance(servers, dict)
    return servers


def test_t_e21_02_sbe_entry_uses_env_reference_only() -> None:
    server = _mcp_servers()["sbe-infrastructure"]
    auth = server["headers"]["Authorization"]
    assert ENV_REFERENCE.fullmatch(auth), "Authorization must be a ${env:NAME} reference"


def test_t_e21_02_mcp_json_has_no_literal_secret() -> None:
    text = MCP_JSON.read_text(encoding="utf-8")
    for shape in SECRET_SHAPES:
        assert not shape.search(text), f"secret-shaped text matched {shape.pattern}"


def test_t_e21_02_terraform_server_is_off_by_default() -> None:
    """D-010: only sbe-infrastructure is a committed MCP server. The HashiCorp server is opt-in and local."""
    assert list(_mcp_servers()) == ["sbe-infrastructure"]


def test_t_n03_core_stack_does_not_depend_on_terraform_mcp() -> None:
    text = (REPO / "docker-compose.yml").read_text(encoding="utf-8").lower()
    assert "terraform-mcp" not in text
    assert "hashicorp-mcp" not in text
    assert _terraform_service()["profiles"] == ["hashicorp-mcp"]


# T-E21-03 -------------------------------------------------------------------------------------------------------------


def test_t_e21_03_rule_file_states_required_rules() -> None:
    text = RULE.read_text(encoding="utf-8").lower()
    assert "never change a provider or module version" in text  # no-upgrade rule
    assert "never call hcp terraform" in text  # no-HCP rule
    assert ".terraform.lock.hcl" in text and "lock file" in text  # lock-file rule
    assert "report it back as an error" in text  # unknown arguments are errors, not guesses


# T-E21-04 -------------------------------------------------------------------------------------------------------------

VERSION_PIN_LINE = re.compile(r"^[+-]\s*(version\s*=|required_providers\b)")
FIXTURE_PROVIDER_DIFF = """\
diff --git a/stacks/net/versions.tf b/stacks/net/versions.tf
--- a/stacks/net/versions.tf
+++ b/stacks/net/versions.tf
@@ -3,7 +3,7 @@ terraform {
   required_providers {
     aws = {
       source  = "hashicorp/aws"
-      version = "~> 5.0"
+      version = "~> 6.0"
     }
   }
 }
"""
FIXTURE_LOCK_DIFF = """\
diff --git a/stacks/net/.terraform.lock.hcl b/stacks/net/.terraform.lock.hcl
--- a/stacks/net/.terraform.lock.hcl
+++ b/stacks/net/.terraform.lock.hcl
@@ -1,2 +1,2 @@
-  version     = "5.80.0"
+  version     = "6.0.0"
"""
FIXTURE_NORMAL_DIFF = """\
diff --git a/stacks/net/main.tf b/stacks/net/main.tf
--- a/stacks/net/main.tf
+++ b/stacks/net/main.tf
@@ -10,7 +10,7 @@ resource "aws_instance" "web" {
   ami           = "ami-placeholder"
-  instance_type = "t3.micro"
+  instance_type = "t3.small"
 }
"""


def _touches_version_pins(diff_text: str) -> bool:
    """Test-local model of the rule: a provider/module pin or lock file change is a version change."""
    for line in diff_text.splitlines():
        if line.startswith("diff --git ") and line.rstrip().endswith(".terraform.lock.hcl"):
            return True
        if VERSION_PIN_LINE.match(line) and not line.startswith(("+++", "---")):
            return True
    return False


def test_t_e21_04_rejects_required_providers_change() -> None:
    assert _touches_version_pins(FIXTURE_PROVIDER_DIFF)


def test_t_e21_04_rejects_lock_file_change() -> None:
    assert _touches_version_pins(FIXTURE_LOCK_DIFF)


def test_t_e21_04_accepts_normal_resource_change() -> None:
    assert not _touches_version_pins(FIXTURE_NORMAL_DIFF)


# Owned files carry no secret-shaped text ------------------------------------------------------------------------------


def test_t_e21_owned_files_have_no_secret_shaped_text() -> None:
    for path in OWNED_NEW_FILES:
        text = path.read_text(encoding="utf-8")
        for shape in SECRET_SHAPES:
            assert not shape.search(text), f"{path.name}: secret-shaped text matched {shape.pattern}"
