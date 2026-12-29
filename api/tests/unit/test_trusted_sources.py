"""Trusted sources and locked versions (F.7). Pure rules, no file or network access.

T-F7-01 module source outside the allowlist is refused; T-F7-02 missing lock file is refused;
T-F7-03 a provider version other than the pinned one is refused. T-F7-04 (init with the network disabled) needs
a real `terraform init` and is not a unit test; it is not covered here.
"""

from __future__ import annotations

import pytest

from app.domain.trusted_sources import (
    AWS_PROVIDER_SOURCE,
    LOCK_FILE_NAME,
    ModuleCall,
    PinnedProvider,
    ProviderDeclaration,
    RefusalReason,
    TrustResult,
    check_lock_content,
    check_lock_presence,
    check_module_sources,
    check_providers,
    combine,
    root_stacks,
)

PINNED = PinnedProvider(version="5.1.0")
ALLOWLIST = frozenset({"git::https://example.invalid/org/modules.git//subnet?ref=v1.0.0"})


def _reasons(result: TrustResult) -> list[RefusalReason]:
    return [refusal.reason for refusal in result.refusals]


def _lock(
    version: str = "5.1.0", hashes: str = '"h1:abcDEF+/=", "zh:0123abcd"', source: str = AWS_PROVIDER_SOURCE
) -> str:
    return (
        '# This file is maintained automatically by "terraform init".\n'
        f'provider "{source}" {{\n'
        f'  version     = "{version}"\n'
        '  constraints = "~> 5.1"\n'
        "  hashes = [\n"
        f"    {hashes},\n"
        "  ]\n"
        "}\n"
    )


# T-F7-03: provider version and source


def test_pinned_provider_at_pinned_version_is_allowed() -> None:
    declarations = [ProviderDeclaration("aws", AWS_PROVIDER_SOURCE, "5.1.0")]
    assert check_providers(declarations, [], PINNED).allowed


def test_exact_constraint_with_single_equals_is_allowed() -> None:
    declarations = [ProviderDeclaration("aws", AWS_PROVIDER_SOURCE, "= 5.1.0")]
    assert check_providers(declarations, [], PINNED).allowed


@pytest.mark.parametrize("version", ["5.0.0", "5.2.0", "~> 5.1", ">= 5.1.0", "== 5.1.0", "5.1", "", "latest"])
def test_provider_version_other_than_pinned_is_refused(version: str) -> None:
    declarations = [ProviderDeclaration("aws", AWS_PROVIDER_SOURCE, version)]
    result = check_providers(declarations, [], PINNED)
    assert _reasons(result) == [RefusalReason.PROVIDER_VERSION_NOT_PINNED]


def test_missing_provider_version_is_refused() -> None:
    result = check_providers([ProviderDeclaration("aws", AWS_PROVIDER_SOURCE, None)], [], PINNED)
    assert _reasons(result) == [RefusalReason.PROVIDER_VERSION_NOT_PINNED]


@pytest.mark.parametrize(
    "declaration",
    [
        ProviderDeclaration("aws", "hashicorp/aws", "5.1.0"),
        ProviderDeclaration("aws", None, "5.1.0"),
        ProviderDeclaration("aws", "registry.example.invalid/evil/aws", "5.1.0"),
        ProviderDeclaration("random", "registry.terraform.io/hashicorp/random", "3.6.0"),
    ],
)
def test_other_provider_source_or_name_is_refused(declaration: ProviderDeclaration) -> None:
    assert _reasons(check_providers([declaration], [], PINNED)) == [RefusalReason.PROVIDER_NOT_ALLOWED]


def test_provider_block_for_another_provider_is_refused() -> None:
    result = check_providers([], ["random", "aws"], PINNED)
    assert _reasons(result) == [RefusalReason.PROVIDER_BLOCK_NOT_ALLOWED]
    assert result.refusals[0].subject == "random"


def test_provider_block_for_the_pinned_provider_is_not_refused_here() -> None:
    assert check_providers([], ["aws"], PINNED).allowed


def test_provider_block_name_that_is_not_an_identifier_is_not_echoed() -> None:
    credential_like = "https://user:FAKE_TOKEN_FOR_TEST@example.invalid"
    result = check_providers([], [credential_like], PINNED)
    assert _reasons(result) == [RefusalReason.PROVIDER_BLOCK_NOT_ALLOWED]
    assert result.refusals[0].subject == "<invalid-name>"
    assert "FAKE_TOKEN_FOR_TEST" not in repr(result)


def test_pinned_version_is_an_input_and_is_never_defaulted() -> None:
    with pytest.raises(TypeError):
        PinnedProvider()  # type: ignore[call-arg]


@pytest.mark.parametrize("version", ["", "latest", "5.1", "~> 5.1", "5.1.0 "])
def test_pinned_version_must_be_an_exact_version(version: str) -> None:
    with pytest.raises(ValueError, match="exact version"):
        PinnedProvider(version=version)


# T-F7-01: module sources


def test_remote_module_source_outside_the_allowlist_is_refused() -> None:
    calls = [ModuleCall("vpc", "envs/dev", "terraform-aws-modules/vpc/aws")]
    result = check_module_sources(calls, ALLOWLIST)
    assert _reasons(result) == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]


def test_git_source_outside_the_allowlist_is_refused() -> None:
    calls = [ModuleCall("x", ".", "git::https://example.invalid/other.git//m?ref=main")]
    assert _reasons(check_module_sources(calls, ALLOWLIST)) == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]


def test_allowlisted_source_is_allowed_only_when_exact() -> None:
    exact = ModuleCall("subnet", "envs/dev", next(iter(ALLOWLIST)))
    assert check_module_sources([exact], ALLOWLIST).allowed
    near = ModuleCall("subnet", "envs/dev", next(iter(ALLOWLIST)) + "x")
    assert _reasons(check_module_sources([near], ALLOWLIST)) == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]


@pytest.mark.parametrize(
    ("stack_dir", "source"),
    [
        ("envs/dev", "./modules/subnet"),
        ("envs/dev", "../../modules/subnet"),
        (".", "./modules/subnet"),
        ("envs/dev", "../dev/modules/x"),
    ],
)
def test_local_module_inside_the_repository_is_allowed(stack_dir: str, source: str) -> None:
    assert check_module_sources([ModuleCall("m", stack_dir, source)]).allowed


@pytest.mark.parametrize(
    ("stack_dir", "source"),
    [
        (".", "../outside"),
        ("envs/dev", "../../../outside"),
        ("envs/dev", "../../.."),
        (".", "./../../outside"),
    ],
)
def test_local_module_that_leaves_the_repository_is_refused(stack_dir: str, source: str) -> None:
    result = check_module_sources([ModuleCall("m", stack_dir, source)])
    assert _reasons(result) == [RefusalReason.MODULE_SOURCE_OUTSIDE_REPO]


@pytest.mark.parametrize("source", ["/etc/modules/x", "C:/modules/x", ".\\modules\\x", "..\\outside", "modules/x"])
def test_absolute_windows_or_bare_local_style_source_is_refused(source: str) -> None:
    result = check_module_sources([ModuleCall("m", "envs/dev", source)])
    assert _reasons(result) == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]


def test_refusal_never_echoes_the_module_source() -> None:
    credential_like = "https://user:FAKE_TOKEN_FOR_TEST@example.invalid/org/mod.git"
    result = check_module_sources([ModuleCall("vpc", "envs/dev", credential_like)], ALLOWLIST)
    assert _reasons(result) == [RefusalReason.MODULE_SOURCE_NOT_ALLOWED]
    assert result.refusals[0].subject == "envs/dev:module.vpc"
    assert "FAKE_TOKEN_FOR_TEST" not in repr(result)


# T-F7-02: lock file presence and root stacks


def test_root_stack_without_lock_file_is_refused() -> None:
    result = check_lock_presence(["envs/dev/main.tf", "envs/dev/variables.tf"], [])
    assert _reasons(result) == [RefusalReason.LOCK_FILE_MISSING]
    assert result.refusals[0].subject == "envs/dev"


def test_root_stack_with_lock_file_is_allowed() -> None:
    files = ["envs/dev/main.tf", f"envs/dev/{LOCK_FILE_NAME}"]
    assert check_lock_presence(files, []).allowed


def test_lock_file_in_another_stack_does_not_satisfy_this_stack() -> None:
    files = ["envs/dev/main.tf", "envs/prod/main.tf", f"envs/prod/{LOCK_FILE_NAME}"]
    result = check_lock_presence(files, [])
    assert [refusal.subject for refusal in result.refusals] == ["envs/dev"]


def test_lock_file_in_a_subdirectory_does_not_satisfy_the_stack() -> None:
    files = ["main.tf", f"nested/{LOCK_FILE_NAME}"]
    assert _reasons(check_lock_presence(files, [])) == [RefusalReason.LOCK_FILE_MISSING]


def test_module_directory_is_not_a_root_stack_and_needs_no_lock() -> None:
    files = ["envs/dev/main.tf", f"envs/dev/{LOCK_FILE_NAME}", "envs/dev/modules/subnet/main.tf"]
    calls = [ModuleCall("subnet", "envs/dev", "./modules/subnet")]
    assert check_lock_presence(files, calls).allowed
    assert root_stacks(files, calls) == frozenset({"envs/dev"})


def test_directory_without_terraform_files_is_not_a_stack() -> None:
    assert check_lock_presence(["README.md", "docs/notes.txt"], []).allowed


def test_lock_file_check_is_presence_only_for_the_content() -> None:
    # Presence is a path test; an empty lock file is still "present" here and fails in the content check.
    files = ["envs/dev/main.tf", f"envs/dev/{LOCK_FILE_NAME}"]
    assert check_lock_presence(files, []).allowed
    assert _reasons(check_lock_content("", PINNED)) == [RefusalReason.LOCK_PROVIDER_MISSING]


# Lock content: provider hash and version


def test_lock_with_pinned_provider_and_hashes_is_allowed() -> None:
    assert check_lock_content(_lock(), PINNED).allowed


def test_lock_version_other_than_pinned_is_refused() -> None:
    assert _reasons(check_lock_content(_lock(version="5.0.0"), PINNED)) == [RefusalReason.LOCK_VERSION_MISMATCH]


def test_lock_without_hashes_is_refused() -> None:
    assert _reasons(check_lock_content(_lock(hashes=""), PINNED)) == [RefusalReason.LOCK_HASH_MISSING]


def test_expected_hash_must_be_in_the_lock() -> None:
    expected = PinnedProvider(version="5.1.0", expected_hash="zh:0123abcd")
    assert check_lock_content(_lock(), expected).allowed
    other = PinnedProvider(version="5.1.0", expected_hash="zh:ffff0000")
    assert _reasons(check_lock_content(_lock(), other)) == [RefusalReason.LOCK_HASH_MISMATCH]


def test_lock_listing_another_provider_is_refused() -> None:
    text = _lock() + _lock(version="3.6.0", source="registry.terraform.io/hashicorp/random")
    result = check_lock_content(text, PINNED)
    assert _reasons(result) == [RefusalReason.LOCK_PROVIDER_NOT_ALLOWED]
    assert result.refusals[0].subject == "registry.terraform.io/hashicorp/random"


def test_lock_with_duplicate_pinned_block_is_refused() -> None:
    assert _reasons(check_lock_content(_lock() + _lock(), PINNED)) == [RefusalReason.LOCK_PROVIDER_DUPLICATE]


def test_lock_without_the_pinned_provider_is_refused() -> None:
    text = _lock(source="registry.terraform.io/hashicorp/random")
    assert RefusalReason.LOCK_PROVIDER_MISSING in _reasons(check_lock_content(text, PINNED))


# Combined result and reason codes


def test_combine_keeps_every_refusal_in_order() -> None:
    providers = check_providers([ProviderDeclaration("aws", AWS_PROVIDER_SOURCE, "5.0.0")], [], PINNED)
    modules = check_module_sources([ModuleCall("vpc", "envs/dev", "terraform-aws-modules/vpc/aws")], ALLOWLIST)
    lock = check_lock_presence(["envs/dev/main.tf"], [])
    combined = combine(providers, modules, lock)
    assert _reasons(combined) == [
        RefusalReason.PROVIDER_VERSION_NOT_PINNED,
        RefusalReason.MODULE_SOURCE_NOT_ALLOWED,
        RefusalReason.LOCK_FILE_MISSING,
    ]
    assert not combined.allowed


def test_reason_codes_are_stable_strings() -> None:
    assert RefusalReason.LOCK_FILE_MISSING.value == "lock-file-missing"
    assert RefusalReason.MODULE_SOURCE_NOT_ALLOWED.value == "module-source-not-allowed"
    assert RefusalReason.PROVIDER_VERSION_NOT_PINNED.value == "provider-version-not-pinned"
