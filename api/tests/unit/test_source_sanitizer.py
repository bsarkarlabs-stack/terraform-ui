"""E.14 sanitized source selection (T-E14-01, T-E14-03). Pure rules: no files, no git, no network.

Every value in this file is a placeholder. The secret-shaped strings are built at run time from fragments, so the
source file itself holds no secret-shaped literal, and no test prints a matched value.
"""

from __future__ import annotations

import pytest

from app.domain.source_sanitizer import Exclusion, select_source_files

# Built at run time: obviously fake, and no secret-shaped literal sits in this file.
FAKE_AWS_KEY_ID = "AKIA" + "0000TESTFAKE0000"
FAKE_GITHUB_TOKEN = "ghp_" + "FAKEplaceholder0000000000"
FAKE_PRIVATE_KEY_HEADER = "-----BEGIN " + "PRIVATE KEY-----"


def _reasons(paths: list[str], contents: dict[str, str] | None = None) -> dict[str, str]:
    selection = select_source_files(paths, contents)
    return {item.path: item.reason for item in selection.excluded}


def test_T_E14_01_terraform_state_files_are_excluded() -> None:
    reasons = _reasons(["terraform.tfstate", "envs/dev/terraform.tfstate.backup", "stack/terraform.tfstate.1700000000"])
    assert reasons == {
        "terraform.tfstate": "terraform-state",
        "envs/dev/terraform.tfstate.backup": "terraform-state",
        "stack/terraform.tfstate.1700000000": "terraform-state",
    }


@pytest.mark.parametrize("path", ["plan.tfplan", "stack/prod.tfplan", "stack/prod.tfplan.json", "tfplan"])
def test_T_E14_01_plan_files_are_excluded(path: str) -> None:
    assert _reasons([path]) == {path: "terraform-plan"}


@pytest.mark.parametrize("path", [".env", ".env.local", "app/.env.production", ".ENV"])
def test_T_E14_01_env_files_are_excluded_at_any_depth(path: str) -> None:
    assert _reasons([path]) == {path: "env-file"}


@pytest.mark.parametrize("path", [".env.example", "app/.env.example", "config.env.example"])
def test_T_E14_01_env_example_files_are_kept(path: str) -> None:
    selection = select_source_files([path])
    assert selection.included == (path,)
    assert selection.excluded == ()


@pytest.mark.parametrize("path", ["dev.tfvars", "envs/prod/prod.tfvars", "vars/dev.tfvars.json"])
def test_T_E14_01_tfvars_files_are_excluded(path: str) -> None:
    assert _reasons([path]) == {path: "tfvars-file"}


def test_T_E14_01_tfvars_example_is_kept() -> None:
    path = "envs/dev/terraform.tfvars.example"
    assert select_source_files([path]).included == (path,)


def test_T_E14_01_git_directory_and_history_are_excluded() -> None:
    paths = [".git/config", ".git/objects/ab/cdef", "nested/.git/HEAD", ".git"]
    reasons = _reasons(paths)
    assert set(reasons) == set(paths)
    assert set(reasons.values()) == {"git-metadata"}


def test_T_E14_01_terraform_local_cache_is_excluded() -> None:
    assert _reasons(["stack/.terraform/providers/x.bin", ".terraform/terraform.tfstate"]) == {
        "stack/.terraform/providers/x.bin": "terraform-local-cache",
        ".terraform/terraform.tfstate": "terraform-local-cache",
    }


def test_T_E14_01_ordinary_terraform_source_is_included() -> None:
    paths = ["main.tf", "modules/network/variables.tf", "README.md", "envs/dev/backend.hcl.example"]
    selection = select_source_files(paths)
    assert selection.included == tuple(sorted(paths))
    assert selection.excluded == ()


def test_T_E14_03_secret_looking_file_name_is_excluded_by_name() -> None:
    path = "keys/deploy.pem"
    selection = select_source_files([path, "main.tf"])
    assert selection.included == ("main.tf",)
    assert selection.excluded == (Exclusion(path, "secret-name"),)


@pytest.mark.parametrize("path", ["ci/id_rsa", "ci/id_rsa.pub", "bundle/cert.p12", "secrets/server.key"])
def test_T_E14_03_key_and_credential_names_are_excluded(path: str) -> None:
    assert _reasons([path]) == {path: "secret-name"}


def test_T_E14_03_secret_content_is_excluded_and_only_the_rule_name_is_returned() -> None:
    path = "modules/app/settings.tf"
    body = f'variable "x" {{ default = "{FAKE_AWS_KEY_ID}" }}\n'
    selection = select_source_files([path, "main.tf"], {path: body, "main.tf": "# clean\n"})
    assert selection.included == ("main.tf",)
    assert selection.excluded == (Exclusion(path, "secret-content", ("aws-access-key-id",)),)
    rendered = repr(selection)
    assert FAKE_AWS_KEY_ID not in rendered
    assert "0000TESTFAKE" not in rendered


@pytest.mark.parametrize(
    ("body", "rules"),
    [
        # The labelled rule (M3) also matches "token = <value>", so both rule names are reported, in rule order.
        (f"token = {FAKE_GITHUB_TOKEN}", ("github-token", "labelled-secret-assignment")),
        (f"{FAKE_PRIVATE_KEY_HEADER}\nFAKEBODY\n", ("private-key-block",)),
    ],
)
def test_T_E14_03_each_secret_value_rule_excludes_the_file(body: str, rules: tuple[str, ...]) -> None:
    selection = select_source_files(["notes/sample.txt"], {"notes/sample.txt": body})
    assert selection.excluded == (Exclusion("notes/sample.txt", "secret-content", rules),)


def test_name_rule_wins_over_content_rule() -> None:
    path = "ci/.env"
    reasons = select_source_files([path], {path: FAKE_GITHUB_TOKEN}).excluded
    assert reasons == (Exclusion(path, "env-file"),)


@pytest.mark.parametrize(
    "path",
    ["/etc/passwd", "../outside.tf", "stack/../../x.tf", "C:/work/main.tf", "dir\\main.tf", "", "a//b.tf", "./main.tf"],
)
def test_unsafe_paths_are_excluded_and_never_included(path: str) -> None:
    selection = select_source_files([path])
    assert selection.included == ()
    assert selection.excluded == (Exclusion(path, "unsafe-path"),)


def test_output_is_sorted_and_duplicates_are_merged() -> None:
    selection = select_source_files(["z.tf", "a.tf", "z.tf", "m/.env", "b.tf"])
    assert selection.included == ("a.tf", "b.tf", "z.tf")
    assert selection.excluded == (Exclusion("m/.env", "env-file"),)


def test_result_is_stable_for_the_same_input() -> None:
    paths = ["main.tf", "x.tfstate", "y.tfvars", ".env"]
    assert select_source_files(paths) == select_source_files(list(reversed(paths)))


def test_paths_without_text_are_not_content_checked() -> None:
    path = "docs/notes.md"
    assert select_source_files([path], None).included == (path,)
    assert select_source_files([path], {}).included == (path,)
