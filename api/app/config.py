"""Application settings from the environment (12-factor). Secrets come from `.env` (git-ignored), never from code.

| Variable                       | Meaning                                                        | Default        |
|--------------------------------|----------------------------------------------------------------|----------------|
| APP_ENV                        | `local` (laptop), `test` (automated tests), other = production | `production` |
| DATABASE_URL                   | Runtime connection (role `sbe_app`). Required in persistent mode | unset       |
| DATABASE_URL_MIGRATE           | Migration connection (role `sbe_owner`), migrate job only      | unset          |
| SBE_STORE                      | `postgres` (persistent) or `memory` (only with APP_ENV=local or test) | `postgres` |
| SBE_AUTH_MODE                  | `none` (401 on project calls), `local_test` (local only), `oidc` (503) | `none`   |
| SBE_DEV_USER                   | Login of the local test identity (`local_test` only)           | `local-owner`  |
| SBE_HEARTBEAT_TIMEOUT_SECONDS  | Session is `lost` after this many seconds without heartbeat    | 120            |
| SBE_SWEEP_SECONDS              | Recovery loop interval                                         | 15             |
| SBE_MAX_ATTEMPTS               | Claims per request before it is Failed (bounded retries)       | 3              |
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta

AUTH_MODES = ("none", "local_test", "oidc")
STORE_MODES = ("postgres", "memory")
NON_PRODUCTION_ENVS = ("local", "test")


class ConfigError(RuntimeError):
    """Raised at startup for an unsafe or incomplete configuration. The message names the variable."""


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

    @property
    def is_local(self) -> bool:
        return self.app_env == "local"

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
        settings = cls(
            app_env=env.get("APP_ENV", "production"),
            database_url=env.get("DATABASE_URL") or None,
            auth_mode=env.get("SBE_AUTH_MODE", "none"),
            dev_user_login=env.get("SBE_DEV_USER", "local-owner"),
            heartbeat_timeout=timedelta(seconds=heartbeat),
            sweep_interval=timedelta(seconds=sweep),
            store=env.get("SBE_STORE", "postgres"),
            max_attempts=attempts,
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
