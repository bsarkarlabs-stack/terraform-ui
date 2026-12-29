"""Environment for the Terraform validator child process (F2-1). Pure rules, no I/O.

The child process gets an allowlist only: PATH from the host, TF_IN_AUTOMATION set to a fixed value, and HOME set to
the disposable workspace. Every other host variable is dropped, cloud credentials included. Values are never copied
into an audit record or an error message; the audit list carries names only.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

TF_IN_AUTOMATION_VALUE = "1"
# Names the child may hold. Only PATH is taken from the host; HOME and TF_IN_AUTOMATION are always set here.
ALLOWED_NAMES: frozenset[str] = frozenset({"PATH", "HOME", "TF_IN_AUTOMATION"})

# Defence in depth on top of the allowlist: a credential-shaped name is never passed, even if it were allowlisted.
CREDENTIAL_PREFIXES: tuple[str, ...] = (
    "AWS_",
    "AMAZON_",
    "GOOGLE_",
    "GCLOUD_",
    "AZURE_",
    "ARM_",
    "TF_VAR_",
    "TF_TOKEN_",
    "GITHUB_",
    "GH_",
    "CURSOR_",
    "SBE_",
)
CREDENTIAL_FRAGMENTS = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|KEY|CREDENTIAL")


def is_credential_name(name: str) -> bool:
    """True when a variable name looks like a cloud credential or platform secret. The value is never inspected."""
    upper = name.upper()
    return upper.startswith(CREDENTIAL_PREFIXES) or CREDENTIAL_FRAGMENTS.search(upper) is not None


def _path_source(host_env: Mapping[str, str]) -> str | None:
    """The host name whose value becomes PATH, or None. Windows names are case-insensitive, so 'Path' counts;
    sorting makes the choice deterministic when several spellings exist."""
    matches = sorted(name for name in host_env if name.upper() == "PATH" and not is_credential_name(name))
    return matches[0] if matches else None


def build_validator_env(host_env: Mapping[str, str], workspace_dir: str) -> dict[str, str]:
    """Return the only environment the validator child may receive.

    Raises ValueError when workspace_dir is empty. The error names no value.
    """
    if not workspace_dir.strip():
        raise ValueError("workspace_dir must be a non-empty path")
    env: dict[str, str] = {"TF_IN_AUTOMATION": TF_IN_AUTOMATION_VALUE, "HOME": workspace_dir}
    source = _path_source(host_env)
    if source is not None:
        env["PATH"] = host_env[source]
    return env


def dropped_env_names(host_env: Mapping[str, str]) -> tuple[str, ...]:
    """Names of host variables that the child does not receive, sorted. Names only, never values."""
    kept = _path_source(host_env)
    return tuple(sorted(name for name in host_env if name != kept))
