"""M3: the secret check also refuses AWS temporary key IDs (ASIA) and labelled assignments of a literal secret.

Every secret-shaped value is test-only and built at runtime from parts, so no secret-shaped literal sits in the source.
"""

from __future__ import annotations

from app.domain.secret_check import contains_secret, secret_rules_in

FAKE_AKIA_KEY = "AKIA" + "0" * 16  # test-only, matches the AKIA rule shape
FAKE_ASIA_KEY = "ASIA" + "0" * 16  # test-only, matches the ASIA rule shape
FAKE_KEY_HEADER = "-----BEGIN " + "RSA " + "PRIVATE KEY-----"  # header line only, no key body
FAKE_LABELLED = "MOCK-value-123"  # test-only literal value, 6+ characters


def test_asia_temporary_key_id_is_refused() -> None:
    assert secret_rules_in(f"key = {FAKE_ASIA_KEY}") == ("aws-temporary-key-id",)
    assert contains_secret(FAKE_ASIA_KEY)
    assert contains_secret({"note": f"session {FAKE_ASIA_KEY}"})


def test_asia_rule_does_not_match_a_short_or_lowercase_prefix() -> None:
    assert secret_rules_in("ASIA" + "0" * 15) == ()  # one character short
    assert secret_rules_in("asia" + "0" * 16) == ()  # the prefix is upper case


def test_akia_is_still_refused_with_its_own_rule_name() -> None:
    assert secret_rules_in(f"x = {FAKE_AKIA_KEY}") == ("aws-access-key-id",)
    assert contains_secret(FAKE_AKIA_KEY)


def test_pem_private_key_header_is_still_refused() -> None:
    assert secret_rules_in(FAKE_KEY_HEADER) == ("private-key-block",)
    assert contains_secret(f"body\n{FAKE_KEY_HEADER}\n")


def test_labelled_password_assignment_is_refused() -> None:
    assert secret_rules_in(f'password = "{FAKE_LABELLED}"') == ("labelled-secret-assignment",)
    assert secret_rules_in(f"db_password: {FAKE_LABELLED}") == ("labelled-secret-assignment",)
    assert contains_secret({"summary": f"passwd={FAKE_LABELLED}"})


def test_labelled_secret_token_and_key_assignments_are_refused() -> None:
    for line in (
        f'client_secret = "{FAKE_LABELLED}"',
        f"api_key = {FAKE_LABELLED}",
        f"API-KEY: {FAKE_LABELLED}",
        f"access_key = {FAKE_LABELLED}",
        f'private_key = "{FAKE_LABELLED}"',
        f"session_token={FAKE_LABELLED}",
    ):
        assert secret_rules_in(line) == ("labelled-secret-assignment",), line
        assert contains_secret(line), line


def test_labelled_assignment_with_a_short_value_is_allowed() -> None:
    assert secret_rules_in('password = "abc"') == ()  # 3 characters, below the 6-character floor
    assert secret_rules_in('token: ""') == ()  # empty value


def test_normal_words_and_terraform_references_are_allowed() -> None:
    assert secret_rules_in("the token is valid") == ()  # no = or : after the label
    assert secret_rules_in("secret handling is documented") == ()
    assert secret_rules_in('password = var.db_password') == ()  # a reference, not a literal
    assert secret_rules_in("secret_arn = aws_secretsmanager_secret.app.arn") == ()
    assert secret_rules_in('password = "${var.db_password}"') == ()  # interpolation, not a literal
    assert not contains_secret("subnet_id = 42")
