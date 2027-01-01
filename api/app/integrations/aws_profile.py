"""Read-only AWS access through a named local AWS CLI profile. The platform stores a reference name only.

The operator's file (SBE_AWS_PROFILES_FILE) maps each read-role reference to a profile name in the operator's own
AWS CLI configuration. Credentials are read from that profile at call time, used in memory for one session, and never
stored, logged or returned. A reference that is not mapped, a profile that cannot be read and an unreadable file all
answer NotConfigured, and none of them echoes the profile's content.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Final

import boto3

from app.integrations.aws_discovery import AwsCredentials, NotConfiguredRoleResolver, RoleResolver
from app.integrations.interfaces import NotConfiguredError

PROFILES_FILE_ENV: Final = "SBE_AWS_PROFILES_FILE"
REFERENCE_PATTERN: Final = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
PROFILE_PATTERN: Final = re.compile(r"[A-Za-z0-9_.@+-]{1,64}")
_NOT_MAPPED: Final = "AWS profile reference is not configured on this installation"


class ProfilesFileError(ValueError):
    """The profiles file is missing, unreadable or not the expected shape. The message never includes its content."""


def parse_profiles(data: object) -> dict[str, str]:
    """{"profiles": {"<reference>": {"profile": "<name>"}}} -> {reference: profile}. Invalid entries are skipped."""
    if not isinstance(data, dict) or not isinstance(data.get("profiles"), dict):
        raise ProfilesFileError("profiles_shape")
    mapped: dict[str, str] = {}
    for reference, entry in data["profiles"].items():
        if not isinstance(reference, str) or REFERENCE_PATTERN.fullmatch(reference) is None:
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("profile"), str):
            continue
        profile = entry["profile"]
        if PROFILE_PATTERN.fullmatch(profile) is None:
            continue
        mapped[reference] = profile
    return mapped


def load_profiles(environ: Mapping[str, str]) -> dict[str, str]:
    """The mapping named by SBE_AWS_PROFILES_FILE. Empty when unset. Read on each call, so edits apply at once."""
    location = (environ.get(PROFILES_FILE_ENV) or "").strip()
    if not location:
        return {}
    file = Path(location)
    if not file.is_absolute() or not file.is_file():
        raise ProfilesFileError("profiles_unreadable")
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProfilesFileError("profiles_unreadable") from exc
    return parse_profiles(data)


class ProfileRoleResolver:
    """Turns a read-role reference into credentials read from the mapped local AWS CLI profile."""

    def __init__(
        self,
        profiles: Mapping[str, str],
        session_factory: Callable[..., Any] = boto3.Session,
    ) -> None:
        self._profiles = dict(profiles)
        self._session_factory = session_factory

    def resolve(self, read_role_ref: str) -> AwsCredentials:
        profile = self._profiles.get(read_role_ref)
        if profile is None:
            raise NotConfiguredError(_NOT_MAPPED)
        try:
            credentials = self._session_factory(profile_name=profile).get_credentials()
        except Exception as exc:  # any failure reading the profile is NotConfigured; its text is never shown
            raise NotConfiguredError("AWS profile could not be read on this installation") from exc
        if credentials is None:
            raise NotConfiguredError("AWS profile has no credentials on this installation")
        frozen = credentials.get_frozen_credentials()
        return AwsCredentials(
            access_key_id=frozen.access_key,
            secret_access_key=frozen.secret_key,
            session_token=frozen.token,
        )


def resolver_from_environment(environ: Mapping[str, str]) -> RoleResolver:
    """The resolver for this installation: profile references when the operator has a file, otherwise not configured."""
    try:
        profiles = load_profiles(environ)
    except ProfilesFileError:
        return NotConfiguredRoleResolver()
    if not profiles:
        return NotConfiguredRoleResolver()
    return ProfileRoleResolver(profiles)


# Local status only. Nothing here reads credentials or calls AWS: "mapped" means the operator's mapping file names a
# profile for the reference. Whether that profile works is checked only when a real AWS connection is approved.
PROFILE_STATES: Final = ("no_reference", "not_mapped", "file_unreadable", "mapped")


def profile_state(read_role_ref: str | None, environ: Mapping[str, str]) -> str:
    if not read_role_ref:
        return "no_reference"
    try:
        profiles = load_profiles(environ)
    except ProfilesFileError:
        return "file_unreadable"
    return "mapped" if read_role_ref in profiles else "not_mapped"
