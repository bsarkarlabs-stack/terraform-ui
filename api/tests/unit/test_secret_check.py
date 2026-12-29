import pytest

from app.domain.secret_check import contains_secret

# Every value below is an obvious placeholder, not a credential.


@pytest.mark.parametrize(
    "text",
    [
        "password = FAKE_PASSWORD_1",
        "password=FAKE_PASSWORD_1",
        "passwd: FAKE_PASSWD_1",
        "secret: FAKE_SECRET_1",
        "secret = FAKE_SECRET_1",
        "token=FAKE_TOKEN_1",
        "Token : FAKE_TOKEN_1",
        "api key: FAKE_API_KEY_1",
        "api_key = FAKE_API_KEY_1",
        "api-key=FAKE_API_KEY_1",
        "access key = FAKE_ACCESS_KEY_1",
        "access_key: FAKE_ACCESS_KEY_1",
        "private key: FAKE_PRIVATE_KEY_1",
        "private_key=FAKE_PRIVATE_KEY_1",
        "PASSWORD = FAKE_PASSWORD_1",
        "db password: FAKE_PASSWORD_1",
        "client_secret = FAKE_SECRET_1",
        "set the value to password = FAKE_PASSWORD_1 and retry",
        'token = "FAKE_TOKEN_1"',
    ],
)
def test_labelled_secret_assignment_in_free_text_is_refused(text: str) -> None:
    assert contains_secret(text)


def test_labelled_assignment_is_refused_inside_a_multiline_text() -> None:
    assert contains_secret("first line is fine\npassword = FAKE_PASSWORD_1\nlast line")


def test_labelled_assignment_is_refused_inside_a_nested_value() -> None:
    assert contains_secret({"notes": ["ok", "api key: FAKE_API_KEY_1"]})


@pytest.mark.parametrize(
    "text",
    [
        "the password field is required",
        "Password rules are shown on the sign-in page",
        "Set the secret in the platform, not in the request",
        "token refresh is handled by the agent",
        "secretary: Jane Doe",
        "tokenizer: unicode-aware splitting",
        "passwords must be rotated every quarter",
        "the secret_name field is required",
        "password",
        "api key",
        "",
    ],
)
def test_normal_text_about_secrets_is_allowed(text: str) -> None:
    assert not contains_secret(text)


def test_known_value_formats_are_still_refused() -> None:
    assert contains_secret("AKIAFAKEFAKEFAKEFAKE")
