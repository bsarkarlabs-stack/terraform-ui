"""Application settings from the environment (12-factor). Secrets come from `.env` (git-ignored), never from code.

| Variable                       | Meaning                                                        | Default        |
|--------------------------------|----------------------------------------------------------------|----------------|
| APP_ENV                        | `local` (laptop), `test` (automated tests), other = production | `production` |
| DATABASE_URL                   | Runtime connection (role `sbe_app`). Required in persistent mode | unset       |
| DATABASE_URL_MIGRATE           | Migration connection (POSTGRES_USER role), migrate job only    | unset          |
| SBE_STORE                      | `postgres` (persistent) or `memory` (only with APP_ENV=local or test) | `postgres` |
| SBE_AUTH_MODE                  | `none` (401 on project calls), `local_test` (local only), `oidc` (503) | `none`   |
| SBE_DEV_USER                   | Login of the local test identity (`local_test` only)           | `local-owner`  |
| SBE_HEARTBEAT_TIMEOUT_SECONDS  | Session is `lost` after this many seconds without heartbeat    | 120            |
| SBE_SWEEP_SECONDS              | Recovery loop interval                                         | 15             |
| SBE_MAX_ATTEMPTS               | Claims per request before it is Failed (bounded retries)       | 3              |
| SBE_DISCOVERY_MINUTES          | Scheduled discovery interval per target; 0 disables it, else 1 to 10080 | 60    |
| SBE_AGENT_SESSION_HOURS        | Agent session lifetime (E.12); expired sessions are refused       | 12             |
| SBE_FEATURE_FLAGS              | Comma list of optional features to turn on (app/feature_flags.py) | none |
| SBE_OWNER_IDP_NAME             | Identity provider name (owner fact)                            | placeholder    |
| SBE_OWNER_TEAM                 | Team roster name (owner fact)                                  | placeholder    |
| SBE_OWNER_GITHUB_LOGINS        | Comma list of GitHub logins (owner fact)                       | placeholders   |
| SBE_OWNER_MEMBERSHIP           | Comma list of `login:role`; logins must be in GITHUB_LOGINS    | placeholders   |
| SBE_OWNER_APPROVERS            | Comma list of approvers; at least two, all distinct            | placeholders   |
| SBE_OWNER_AUTOMATION_REPO      | Automation repository name (owner fact)                        | placeholder    |

Defaults (dev-14): `placeholder-idp`, `placeholder-team`, `github-user-placeholder-1` and `-2` (logins),
`github-user-placeholder-1:requester` and `github-user-placeholder-2:approver` (membership),
`approver-placeholder-1` and `approver-placeholder-2` (approvers), `placeholder-automation-repo`.
An owner value that still holds a placeholder has status `PLACEHOLDER-OWNER-REVIEW`.
Outside `APP_ENV=local` those values are refused by `AppSettings.require_owner_config()` (fail closed).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from app.feature_flags import parse_feature_flags

AUTH_MODES = ("none", "local_test", "oidc")
STORE_MODES = ("postgres", "memory")
NON_PRODUCTION_ENVS = ("local", "test")
DISCOVERY_MINUTES_DEFAULT = 60
DISCOVERY_MINUTES_MAX = 10080  # one week
AGENT_SESSION_HOURS_DEFAULT = 12
AGENT_SESSION_HOURS_MAX = 168  # one week
_WHOLE_NUMBER_RE = re.compile(r"[0-9]{1,6}")

# Owner placeholders (dev-14). Clearly fake values until the owner supplies the real facts (docs/design/auth.md).
PLACEHOLDER_STATUS = "PLACEHOLDER-OWNER-REVIEW"
OWNER_SUPPLIED_STATUS = "OWNER-SUPPLIED"
PLACEHOLDER_MARKER = "placeholder"
APPROVER_MINIMUM = 2
OWNER_ROLES = ("viewer", "requester", "approver", "auditor", "admin")  # same names as app/auth/rbac.py PERMISSIONS
DEFAULT_IDP_NAME = "placeholder-idp"
DEFAULT_TEAM = "placeholder-team"
DEFAULT_GITHUB_LOGINS = ("github-user-placeholder-1", "github-user-placeholder-2")
DEFAULT_MEMBERSHIP = (("github-user-placeholder-1", "requester"), ("github-user-placeholder-2", "approver"))
DEFAULT_APPROVERS = ("approver-placeholder-1", "approver-placeholder-2")
DEFAULT_AUTOMATION_REPO = "placeholder-automation-repo"
_OWNER_LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}")
_AWS_ACCOUNT_ID_RE = re.compile(r"[0-9]{12}")


class ConfigError(RuntimeError):
    """Raised at startup for an unsafe or incomplete configuration. The message names the variable."""


def is_placeholder_value(value: str) -> bool:
    """A value is a placeholder when it carries the placeholder marker (for example `placeholder-idp`)."""
    return PLACEHOLDER_MARKER in value.lower()


@dataclass(frozen=True)
class OwnerValue:
    """One owner-level fact and its review status. The status is what the UI and the API show."""

    value: str
    status: str

    @classmethod
    def of(cls, value: str, *, proposed: bool = False) -> OwnerValue:
        """proposed=True marks a value the owner has not confirmed (for example the default roles)."""
        placeholder = proposed or is_placeholder_value(value)
        return cls(value=value, status=PLACEHOLDER_STATUS if placeholder else OWNER_SUPPLIED_STATUS)

    @property
    def is_placeholder(self) -> bool:
        return self.status == PLACEHOLDER_STATUS

    def public(self) -> dict[str, str]:
        return {"value": self.value, "status": self.status}


@dataclass(frozen=True)
class OwnerMembership:
    """One membership line: a GitHub login and the role it holds. Project and target live in the database."""

    github_login: OwnerValue
    role: OwnerValue

    def public(self) -> dict[str, dict[str, str]]:
        return {"github_login": self.github_login.public(), "role": self.role.public()}


def validate_approvers(approvers: Sequence[str]) -> None:
    """Separation of duties needs at least two approvers, and two entries for the same person do not count."""
    if len(approvers) < APPROVER_MINIMUM:
        raise ConfigError(f"SBE_OWNER_APPROVERS must list at least {APPROVER_MINIMUM} approvers.")
    if len(set(approvers)) != len(approvers):
        raise ConfigError("SBE_OWNER_APPROVERS must not list the same approver twice.")


def _owner_label(name: str, raw: str) -> str:
    """A short label (login, team, repository or identity provider name). No ARN, no account ID, no path."""
    if _AWS_ACCOUNT_ID_RE.fullmatch(raw) is not None:
        raise ConfigError(f"{name} must not be an AWS account ID.")
    if _OWNER_LABEL_RE.fullmatch(raw) is None:
        raise ConfigError(f"{name} must be a short name: letters, digits, dot, underscore or hyphen (max 63).")
    return raw


def _owner_list(environ: Mapping[str, str], name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    items = tuple(part.strip() for part in raw.split(",") if part.strip())
    if not items:
        return default
    return tuple(_owner_label(name, item) for item in items)


def _owner_membership(environ: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    raw = environ.get("SBE_OWNER_MEMBERSHIP", "").strip()
    if not raw:
        return DEFAULT_MEMBERSHIP
    pairs: list[tuple[str, str]] = []
    for part in raw.split(","):
        text = part.strip()
        if not text:
            continue
        halves = text.split(":")
        if len(halves) != 2:
            raise ConfigError("SBE_OWNER_MEMBERSHIP must be a comma list of login:role pairs.")
        login = _owner_label("SBE_OWNER_MEMBERSHIP", halves[0].strip())
        role = halves[1].strip()
        if role not in OWNER_ROLES:
            raise ConfigError(f"SBE_OWNER_MEMBERSHIP role must be one of: {', '.join(OWNER_ROLES)}.")
        pairs.append((login, role))
    return tuple(pairs) if pairs else DEFAULT_MEMBERSHIP


@dataclass(frozen=True)
class OwnerConfig:
    """Owner-level facts that the owner has not given yet. Defaults are placeholders (dev-14).

    The approver rule (at least two, all distinct) and the membership rule (each login is listed, each role is a
    known role) are checked on construction, so a bad value cannot reach the rest of the code.
    """

    idp_name: OwnerValue
    team: OwnerValue
    github_logins: tuple[OwnerValue, ...]
    membership: tuple[OwnerMembership, ...]
    approvers: tuple[OwnerValue, ...]
    automation_repo: OwnerValue

    def __post_init__(self) -> None:
        validate_approvers([approver.value for approver in self.approvers])
        known_logins = {login.value for login in self.github_logins}
        for line in self.membership:
            if line.github_login.value not in known_logins:
                raise ConfigError("SBE_OWNER_MEMBERSHIP logins must also be listed in SBE_OWNER_GITHUB_LOGINS.")
            if line.role.value not in OWNER_ROLES:
                raise ConfigError(f"SBE_OWNER_MEMBERSHIP role must be one of: {', '.join(OWNER_ROLES)}.")

    @classmethod
    def placeholders(cls) -> OwnerConfig:
        return cls.from_environ({})

    @classmethod
    def from_environ(cls, environ: Mapping[str, str]) -> OwnerConfig:
        idp = environ.get("SBE_OWNER_IDP_NAME", "").strip()
        team = environ.get("SBE_OWNER_TEAM", "").strip()
        repo = environ.get("SBE_OWNER_AUTOMATION_REPO", "").strip()
        logins = _owner_list(environ, "SBE_OWNER_GITHUB_LOGINS", DEFAULT_GITHUB_LOGINS)
        approvers = _owner_list(environ, "SBE_OWNER_APPROVERS", DEFAULT_APPROVERS)
        membership = _owner_membership(environ)
        # Roles from the default list are proposals until the owner confirms them (docs/design/auth.md).
        roles_proposed = not environ.get("SBE_OWNER_MEMBERSHIP", "").strip()
        return cls(
            idp_name=OwnerValue.of(_owner_label("SBE_OWNER_IDP_NAME", idp) if idp else DEFAULT_IDP_NAME),
            team=OwnerValue.of(_owner_label("SBE_OWNER_TEAM", team) if team else DEFAULT_TEAM),
            github_logins=tuple(OwnerValue.of(login) for login in logins),
            membership=tuple(
                OwnerMembership(
                    github_login=OwnerValue.of(login),
                    role=OwnerValue.of(role, proposed=roles_proposed),
                )
                for login, role in membership
            ),
            approvers=tuple(OwnerValue.of(approver) for approver in approvers),
            automation_repo=OwnerValue.of(
                _owner_label("SBE_OWNER_AUTOMATION_REPO", repo) if repo else DEFAULT_AUTOMATION_REPO
            ),
        )

    def placeholder_fields(self) -> tuple[str, ...]:
        """Names of the owner fields that still hold a placeholder. Empty when every fact is owner-supplied."""
        named: list[tuple[str, OwnerValue]] = [("idp_name", self.idp_name), ("team", self.team)]
        named += [(f"github_logins[{i}]", v) for i, v in enumerate(self.github_logins)]
        named += [(f"membership[{i}].github_login", m.github_login) for i, m in enumerate(self.membership)]
        named += [(f"membership[{i}].role", m.role) for i, m in enumerate(self.membership)]
        named += [(f"approvers[{i}]", v) for i, v in enumerate(self.approvers)]
        named.append(("automation_repo", self.automation_repo))
        return tuple(name for name, value in named if value.is_placeholder)

    @property
    def uses_placeholders(self) -> bool:
        return bool(self.placeholder_fields())

    def require_usable(self, app_env: str) -> None:
        """Fail closed: placeholder owner values are allowed only with APP_ENV=local. Any other value refuses."""
        if app_env == "local":
            return
        fields = self.placeholder_fields()
        if fields:
            raise ConfigError(
                "owner placeholder values are refused outside APP_ENV=local "
                f"({', '.join(fields)}). Set the SBE_OWNER_* variables to the owner's values."
            )

    def public(self) -> dict[str, Any]:
        """The owner facts with their status, for the UI and the API. Contains no secret (there is none here)."""
        return {
            "idp_name": self.idp_name.public(),
            "team": self.team.public(),
            "github_logins": [login.public() for login in self.github_logins],
            "membership": [line.public() for line in self.membership],
            "approvers": [approver.public() for approver in self.approvers],
            "automation_repo": self.automation_repo.public(),
        }


def parse_discovery_minutes(raw: str) -> int:
    """SBE_DISCOVERY_MINUTES: 0 disables the schedule; otherwise 1 to 10080 minutes. Blank means the default."""
    text = raw.strip()
    if not text:
        return DISCOVERY_MINUTES_DEFAULT
    if _WHOLE_NUMBER_RE.fullmatch(text) is None:
        raise ConfigError("SBE_DISCOVERY_MINUTES must be a whole number of minutes (0 disables the schedule).")
    minutes = int(text)
    if minutes != 0 and not 1 <= minutes <= DISCOVERY_MINUTES_MAX:
        raise ConfigError(f"SBE_DISCOVERY_MINUTES must be 0 (disabled) or between 1 and {DISCOVERY_MINUTES_MAX}.")
    return minutes


def parse_agent_session_hours(raw: str) -> int:
    """SBE_AGENT_SESSION_HOURS (E.12): whole hours, 1 to 168. Blank means the default (12)."""
    text = raw.strip()
    if not text:
        return AGENT_SESSION_HOURS_DEFAULT
    if _WHOLE_NUMBER_RE.fullmatch(text) is None:
        raise ConfigError("SBE_AGENT_SESSION_HOURS must be a whole number of hours.")
    hours = int(text)
    if not 1 <= hours <= AGENT_SESSION_HOURS_MAX:
        raise ConfigError(f"SBE_AGENT_SESSION_HOURS must be between 1 and {AGENT_SESSION_HOURS_MAX}.")
    return hours


@dataclass(frozen=True)
class AppSettings:
    app_env: str
    database_url: str | None
    auth_mode: str
    dev_user_login: str
    heartbeat_timeout: timedelta
    sweep_interval: timedelta
    store: str = "postgres"
    max_attempts: int = 3
    discovery_minutes: int = DISCOVERY_MINUTES_DEFAULT  # 0 means the scheduled discovery is disabled
    agent_session_hours: int = AGENT_SESSION_HOURS_DEFAULT
    owner: OwnerConfig = field(default_factory=OwnerConfig.placeholders)
    features: frozenset[str] = frozenset()  # enabled feature flags; none by default

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"

    def require_owner_config(self) -> OwnerConfig:
        """The owner facts, for any code that uses them. Outside APP_ENV=local a placeholder value is refused."""
        self.owner.require_usable(self.app_env)
        return self.owner

    @property
    def is_non_production(self) -> bool:
        return self.app_env in NON_PRODUCTION_ENVS

    @classmethod
    def from_env(cls) -> AppSettings:
        env = os.environ
        heartbeat = int(env.get("SBE_HEARTBEAT_TIMEOUT_SECONDS", "120"))
        sweep = int(env.get("SBE_SWEEP_SECONDS", "15"))
        attempts = int(env.get("SBE_MAX_ATTEMPTS", "3"))
        if not 10 <= heartbeat <= 3600:
            raise ConfigError("SBE_HEARTBEAT_TIMEOUT_SECONDS must be between 10 and 3600.")
        if not 1 <= sweep <= 300:
            raise ConfigError("SBE_SWEEP_SECONDS must be between 1 and 300.")
        if not 1 <= attempts <= 10:
            raise ConfigError("SBE_MAX_ATTEMPTS must be between 1 and 10.")
        session_hours = parse_agent_session_hours(env.get("SBE_AGENT_SESSION_HOURS", ""))
        app_env = env.get("APP_ENV", "production")
        try:
            features = parse_feature_flags(
                env.get("SBE_FEATURE_FLAGS", ""), non_production=app_env in NON_PRODUCTION_ENVS
            )
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
        settings = cls(
            app_env=app_env,
            database_url=env.get("DATABASE_URL") or None,
            auth_mode=env.get("SBE_AUTH_MODE", "none"),
            dev_user_login=env.get("SBE_DEV_USER", "local-owner"),
            heartbeat_timeout=timedelta(seconds=heartbeat),
            sweep_interval=timedelta(seconds=sweep),
            store=env.get("SBE_STORE", "postgres"),
            max_attempts=attempts,
            discovery_minutes=parse_discovery_minutes(env.get("SBE_DISCOVERY_MINUTES", "")),
            agent_session_hours=session_hours,
            owner=OwnerConfig.from_environ(env),
            features=features,
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.auth_mode not in AUTH_MODES:
            raise ConfigError(f"SBE_AUTH_MODE must be one of: {', '.join(AUTH_MODES)}.")
        if self.auth_mode == "local_test" and not self.is_local:
            # Fail closed: the local test identity must never run outside the laptop stack.
            raise ConfigError("SBE_AUTH_MODE=local_test is allowed only when APP_ENV=local.")
        if self.store not in STORE_MODES:
            raise ConfigError(f"SBE_STORE must be one of: {', '.join(STORE_MODES)}.")
        if self.store == "memory" and not self.is_non_production:
            # In-memory state is lost on restart. It is allowed only in a configured non-production environment.
            raise ConfigError("SBE_STORE=memory is allowed only when APP_ENV=local or APP_ENV=test.")
