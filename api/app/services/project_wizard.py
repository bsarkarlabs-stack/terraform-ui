"""Create Project wizard: the rules for each step, and the check that a saved draft can become a project.

Pure functions only: no network, no Git provider call, no credential, and no Terraform text. Cursor writes Terraform.
The wizard stores the tag policy as data; it never renders HCL (locals, default_tags) itself.

Steps that are not validated yet (accounts, environments, governance) are stored with the draft and reported as
"not validated", so nobody mistakes stored answers for checked ones. Step 7 (team) checks the format of the admin
entries only: they are not checked against users and not granted (access is set after creation).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from app.discovery.config import has_account_id
from app.domain.environment_types import ENVIRONMENT_NAME_MAX, ENVIRONMENT_TYPES
from app.domain.secret_check import contains_secret

DEFAULT_MANDATORY_TAGS: tuple[str, ...] = (
    "Project",
    "Environment",
    "Owner",
    "Application",
    "CostCenter",
    "BusinessUnit",
    "ManagedBy",
    "DataClassification",
    "Criticality",
)
ENVIRONMENT_VALUES = ("dev", "uat", "staging", "production")
CRITICALITY_VALUES = ("low", "medium", "high", "critical")
DATA_CLASSIFICATION_VALUES = ("public", "internal", "confidential", "restricted")
# Values with a fixed list. Any other mandatory tag takes a plain value.
FIXED_VALUES: dict[str, tuple[str, ...]] = {
    "Environment": ENVIRONMENT_VALUES,
    "Criticality": CRITICALITY_VALUES,
    "DataClassification": DATA_CLASSIFICATION_VALUES,
}

# Provider and the one host each provider's repository URL may use. A self-hosted host needs a reviewed change.
PROVIDER_HOSTS: dict[str, str] = {
    "github": "github.com",
    "gitlab": "gitlab.com",
    "bitbucket": "bitbucket.org",
    "azure_devops": "dev.azure.com",
}

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
TAG_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
TAG_VALUE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-/:@+=]{0,127}$")
BRANCH_RE = re.compile(r"^(?!.*\.\.)(?![/-])[A-Za-z0-9._/-]{1,128}$")
RELATIVE_PATH_RE = re.compile(r"^(?!/)(?!.*\.\.)(?!.*//)[A-Za-z0-9._/-]{1,200}$")
MAX_CUSTOM_TAGS = 20
MAX_BRANCHES = 20

STEP_TITLES: dict[int, str] = {
    1: "Project information and mandatory tags",
    2: "Git repository and branch",
    3: "Cloud account integration",
    4: "Environment configuration",
    5: "Terraform configuration and code discovery",
    6: "Cursor and MCP integration",
    7: "Team and access management",
    8: "Automation and governance",
    9: "Review and validation",
}
# Steps with rules in this release. The others store answers only.
VALIDATED_STEPS: tuple[int, ...] = (1, 2, 5, 7)
# Shown at check time when another project already uses the short name (the router looks the slug up).
SLUG_TAKEN_MESSAGE = "Another project already uses this short name. Choose a different one."


@dataclass(frozen=True)
class Issue:
    field: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "message": self.message}


def mandatory_tags() -> tuple[str, ...]:
    """Enterprise mandatory tag names. SBE_MANDATORY_TAGS (comma list) overrides the default for an installation."""
    raw = os.environ.get("SBE_MANDATORY_TAGS", "").strip()
    if not raw:
        return DEFAULT_MANDATORY_TAGS
    names = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not names or any(TAG_KEY_RE.fullmatch(name) is None for name in names):
        raise ValueError("SBE_MANDATORY_TAGS must be a comma list of plain tag names")
    return names


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _tag_value_issues(field: str, tag: str, value: str) -> list[Issue]:
    if not value:
        return [Issue(field, f"Enter a value for {tag}.")]
    if has_account_id(value):
        return [Issue(field, "An AWS account ID is not allowed in a tag.")]
    if contains_secret(value):
        return [Issue(field, "This value looks like a secret and is not stored.")]
    if tag in FIXED_VALUES:
        if value not in FIXED_VALUES[tag]:
            return [Issue(field, f"{tag} must be one of: {', '.join(FIXED_VALUES[tag])}.")]
        return []
    if TAG_VALUE_RE.fullmatch(value) is None:
        return [Issue(field, f"{tag} may use letters, numbers, spaces and _ . - / : @ + =, up to 128 characters.")]
    return []


def validate_project(payload: dict[str, Any]) -> list[Issue]:
    """Step 1: project identity and the mandatory tags. Optional fields are described in the UI as Optional."""
    project = payload.get("project") if isinstance(payload.get("project"), dict) else {}
    issues: list[Issue] = []
    slug = _text(project.get("slug"))
    if SLUG_RE.fullmatch(slug) is None:
        issues.append(
            Issue("project.slug", "Use 2 to 63 lowercase letters, numbers or dashes, starting with a letter or number.")
        )
    name = _text(project.get("name"))
    if not 1 <= len(name) <= 120:
        issues.append(Issue("project.name", "Enter a project name of up to 120 characters."))
    elif contains_secret(name) or has_account_id(name):
        issues.append(Issue("project.name", "The project name must not contain a secret or an AWS account ID."))
    description = _text(project.get("description"))
    if len(description) > 500:
        issues.append(Issue("project.description", "The description is limited to 500 characters."))

    tags = project.get("tags") if isinstance(project.get("tags"), dict) else {}
    for tag in mandatory_tags():
        issues.extend(_tag_value_issues(f"project.tags.{tag}", tag, _text(tags.get(tag))))

    custom = project.get("custom_tags") or []
    if not isinstance(custom, list) or len(custom) > MAX_CUSTOM_TAGS:
        issues.append(Issue("project.custom_tags", f"Use a list of up to {MAX_CUSTOM_TAGS} custom tags."))
        return issues
    seen = set(mandatory_tags())
    for index, entry in enumerate(custom):
        key = _text(entry.get("key")) if isinstance(entry, dict) else ""
        value = _text(entry.get("value")) if isinstance(entry, dict) else ""
        field = f"project.custom_tags.{index}"
        if TAG_KEY_RE.fullmatch(key) is None:
            issues.append(Issue(field, "A custom tag key starts with a letter and uses letters, numbers, _ or -."))
        elif key in seen:
            issues.append(Issue(field, f"{key} is already a mandatory tag or another custom tag."))
        else:
            seen.add(key)
        if TAG_VALUE_RE.fullmatch(value) is None or has_account_id(value) or contains_secret(value):
            issues.append(Issue(field, "A custom tag value uses letters, numbers and _ . - / : @ + = only."))
    return issues


def _repo_issues(provider: str, url: str) -> list[Issue]:
    field = "git.repository_url"
    if not url or any(ch.isspace() for ch in url):
        return [Issue(field, "Enter the repository URL without spaces.")]
    parts = urlsplit(url)
    if parts.scheme != "https":
        return [Issue(field, "Use an https repository URL.")]
    if parts.username or parts.password or "@" in parts.netloc:
        return [Issue(field, "Remove credentials from the URL. Access is granted by the platform, not in the URL.")]
    if parts.query or parts.fragment:
        return [Issue(field, "Remove the query and fragment from the repository URL.")]
    if parts.hostname != PROVIDER_HOSTS[provider]:
        return [Issue(field, f"This {provider} repository must be on {PROVIDER_HOSTS[provider]}.")]
    segments = [segment for segment in parts.path.split("/") if segment]
    if provider == "azure_devops":
        if len(segments) < 4 or segments[2] != "_git":
            return [Issue(field, "Use the form https://dev.azure.com/organization/project/_git/repository.")]
    elif len(segments) < 2:
        return [Issue(field, "Use the form https://host/owner/repository.")]
    return []


# A source name is a registry key, the same rule as the registry file and the database check: lowercase letters,
# digits and dash. The path never comes from the form.
SOURCE_NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def validate_git(payload: dict[str, Any]) -> list[Issue]:
    """Step 2: provider, repository URL, default branch and the branches the project tracks. No network call."""
    git = payload.get("git") if isinstance(payload.get("git"), dict) else {}
    issues: list[Issue] = []
    provider = _text(git.get("provider"))
    if provider not in PROVIDER_HOSTS:
        issues.append(Issue("git.provider", f"Choose one of: {', '.join(PROVIDER_HOSTS)}."))
        provider = ""
    if provider:
        issues.extend(_repo_issues(provider, _text(git.get("repository_url"))))
    branch = _text(git.get("default_branch"))
    if BRANCH_RE.fullmatch(branch) is None:
        issues.append(Issue("git.default_branch", "Enter a branch name such as main."))
    source_name = _text(git.get("source_name"))
    if source_name and SOURCE_NAME_RE.fullmatch(source_name) is None:
        issues.append(Issue("git.source_name", "Choose a local source from the list."))
    branches = git.get("branches") or []
    if not isinstance(branches, list) or len(branches) > MAX_BRANCHES:
        issues.append(Issue("git.branches", f"Use a list of up to {MAX_BRANCHES} branches."))
    else:
        for index, name in enumerate(branches):
            if BRANCH_RE.fullmatch(_text(name)) is None:
                issues.append(Issue(f"git.branches.{index}", "Enter a valid branch name."))
    return issues


def validate_terraform(payload: dict[str, Any]) -> list[Issue]:
    """Step 5: where the Terraform lives. A relative folder inside the repository, never an absolute or .. path."""
    tf = payload.get("terraform") if isinstance(payload.get("terraform"), dict) else {}
    issues: list[Issue] = []
    directory = _text(tf.get("directory")) or "."
    if directory != "." and RELATIVE_PATH_RE.fullmatch(directory) is None:
        issues.append(
            Issue(
                "terraform.directory",
                "Use a folder inside the repository, such as envs/network, or '.' for the root.",
            )
        )
    modules = _text(tf.get("modules_directory"))
    if modules and RELATIVE_PATH_RE.fullmatch(modules) is None:
        issues.append(Issue("terraform.modules_directory", "Use a folder inside the repository, such as modules."))
    return issues


MAX_ADMINS = 20
ADMIN_LOGIN_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
ADMIN_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,24}")
ADMIN_MAX_LENGTH = 254


def validate_team(payload: dict[str, Any]) -> list[Issue]:
    """Step 7: the project admins, as user logins or email addresses.

    Format only: not checked against users, not granted.
    """
    team = payload.get("team") if isinstance(payload.get("team"), dict) else {}
    admins = team.get("admins") or []
    if not isinstance(admins, list) or len(admins) > MAX_ADMINS:
        return [Issue("team.admins", f"Use a list of up to {MAX_ADMINS} admins.")]
    issues: list[Issue] = []
    seen: set[str] = set()
    for index, entry in enumerate(admins):
        field = f"team.admins.{index}"
        value = _text(entry)
        if value == "":
            issues.append(Issue(field, "An admin entry is empty."))
        elif contains_secret(value) or has_account_id(value):
            issues.append(Issue(field, "This admin entry looks like a secret or an AWS account ID and is not stored."))
        elif len(value) > ADMIN_MAX_LENGTH or not (ADMIN_LOGIN_RE.fullmatch(value) or ADMIN_EMAIL_RE.fullmatch(value)):
            issues.append(Issue(field, "Use a user login or an email address, such as alice or alice@example.com."))
        elif value.lower() in seen:
            issues.append(Issue(field, "This admin is listed more than once."))
        else:
            seen.add(value.lower())
    return issues


def validate_draft(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """Each step's status: valid, invalid with its issues, or not_validated (stored only)."""
    checks = {1: validate_project, 2: validate_git, 5: validate_terraform, 7: validate_team}
    report: dict[int, dict[str, Any]] = {}
    for step in range(1, 10):
        if step in checks:
            found = checks[step](payload)
            report[step] = {
                "title": STEP_TITLES[step],
                "status": "invalid" if found else "valid",
                "issues": [issue.as_dict() for issue in found],
            }
        else:
            report[step] = {"title": STEP_TITLES[step], "status": "not_validated", "issues": []}
    return report


def blocking_issues(payload: dict[str, Any]) -> list[Issue]:
    """The issues that stop project creation: every validated step, not the stored-only ones."""
    return validate_project(payload) + validate_git(payload) + validate_terraform(payload) + validate_team(payload)


def refused_text_path(value: Any, path: str = "") -> str | None:
    """Where the first text value that looks like a secret sits (for example git.branches.0), or None.

    Runs on every saved draft, so text in steps that are only stored is checked too. The value is never returned.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            found = refused_text_path(item, f"{path}.{key}" if path else str(key))
            if found is not None:
                return found
        return None
    if isinstance(value, list):
        for index, item in enumerate(value):
            found = refused_text_path(item, f"{path}.{index}" if path else str(index))
            if found is not None:
                return found
        return None
    if isinstance(value, str) and contains_secret(value):
        return path or "payload"
    return None


# Suggested targets. The TYPE is one of the environment types (app/domain/environment_types.py). A wizard name that is
# exactly a type (dev, qa, staging, uat, production) becomes that type; any other name becomes type "custom" with the
# name kept. Suggestions are proposals only: the user edits and adds each one on the project page.
# Same shape as the region label the targets API accepts (app/integrations/aws_discovery.py _REGION_RE).
REGION_LABEL_RE = re.compile(r"[a-z]{2}(?:-[a-z]+)+-\d{1,2}")
TARGET_LABEL_MAX = 120
# The environment types a target may take (the targets API accepts these, plus the legacy "other").
TARGET_ENVIRONMENTS: tuple[str, ...] = ENVIRONMENT_TYPES
TARGET_KEY_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def _suggested_key(name: str, taken: set[str]) -> str | None:
    base = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")[:63].rstrip("-")
    if TARGET_KEY_RE.fullmatch(base) is None:
        return None
    key, number = base, 2
    while key in taken:
        suffix = f"-{number}"
        key = base[: 63 - len(suffix)].rstrip("-") + suffix
        number += 1
    return key


def suggest_targets(payload: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """Proposed targets from the wizard's environments and region: ({key, label, environment, environment_name,
    region_label} entries, unmapped names). Nothing is created. No region, or a region that is not a valid label, gives
    no suggestions. Every name maps to a type or to custom, so the unmapped list is always empty; it stays in the
    return value for the create response's existing shape."""
    project = payload.get("project") if isinstance(payload.get("project"), dict) else {}
    cloud = payload.get("cloud") if isinstance(payload.get("cloud"), dict) else {}
    region = _text(cloud.get("region"))
    if REGION_LABEL_RE.fullmatch(region) is None:
        return [], []
    names = payload.get("environments") if isinstance(payload.get("environments"), list) else []
    project_name = _text(project.get("name"))
    suggestions: list[dict[str, str]] = []
    seen: set[str] = set()
    taken: set[str] = set()
    for raw in names:
        name = _text(raw)[:ENVIRONMENT_NAME_MAX]
        if not name or name.lower() in seen or has_account_id(name) or contains_secret(name):
            continue
        seen.add(name.lower())
        environment = name.lower() if name.lower() in ENVIRONMENT_TYPES and name.lower() != "custom" else "custom"
        key = _suggested_key(name, taken)
        if key is None:
            continue
        taken.add(key)
        label = f"{project_name} {name}".strip()[:TARGET_LABEL_MAX]
        suggestions.append(
            {
                "key": key,
                "label": label,
                "environment": environment,
                "environment_name": name,
                "region_label": region,
            }
        )
    return suggestions, []
