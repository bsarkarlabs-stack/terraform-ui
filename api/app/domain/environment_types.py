"""Environment TYPE and environment NAME (Task 1, migration 0037).

The TYPE is a fixed list the platform understands: dev, qa, staging, uat, production, custom. It is what policy and
validation read. The NAME is customer-defined text (for example "payments-staging-eu"), stored next to the type, so one
project can have several environments of the same type.

Backward compatibility: rows written before 0037 may hold "other". It is read as type "custom", and it is still accepted
as input (and stored as "custom") so existing clients keep working. No other value is accepted.

Policy: the approval and security gates are keyed to the production type only, through `gate_key`. Dev, QA, staging,
UAT and custom never receive the production gate, and production always does.

Pure functions only: no database, no network.
"""

from __future__ import annotations

ENVIRONMENT_TYPES: tuple[str, ...] = ("dev", "qa", "staging", "uat", "production", "custom")
LEGACY_OTHER = "other"
# Every value the environment columns may hold: the types, plus the legacy value still present in old rows.
STORED_ENVIRONMENTS: tuple[str, ...] = (*ENVIRONMENT_TYPES, LEGACY_OTHER)
PRODUCTION_TYPE = "production"
# The gate a production target or account receives. Every other type receives the standard gate.
GATE_PRODUCTION = "production"
GATE_STANDARD = "standard"
ENVIRONMENT_NAME_MAX = 64


class UnknownEnvironmentError(ValueError):
    """A value that is neither a type nor the legacy value. The value is not echoed."""


def environment_type(value: str) -> str:
    """The type of a stored or sent environment value. The legacy "other" reads as "custom"."""
    if value == LEGACY_OTHER:
        return "custom"
    if value in ENVIRONMENT_TYPES:
        return value
    raise UnknownEnvironmentError("unknown environment type")


def normalise_for_storage(value: str) -> str:
    """The value a new row is written with: the type, with the legacy "other" written as "custom"."""
    return environment_type(value)


def gate_key(value: str) -> str:
    """The policy key an environment value falls under. Only the production type gets the production gate."""
    return GATE_PRODUCTION if environment_type(value) == PRODUCTION_TYPE else GATE_STANDARD


def same_type(first: str, second: str) -> bool:
    """True when two environment values name the same type (used for the target-to-account match, D-031)."""
    return environment_type(first) == environment_type(second)
