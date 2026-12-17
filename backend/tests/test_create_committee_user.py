import builtins

import pytest
from getpass import GetPassWarning

from backend import create_committee_user


@pytest.mark.parametrize(
    ("password", "confirmation"),
    [
        ("short", "short"),
        ("long-enough-password", "different-password"),
    ],
)
def test_password_validation_rejects_short_or_mismatched(password, confirmation):
    with pytest.raises(ValueError, match="match and contain at least 12 characters"):
        create_committee_user.validate_passwords(password, confirmation)


def test_password_validation_accepts_matching_password_at_minimum_length():
    assert create_committee_user.validate_passwords("123456789012", "123456789012") is None


def test_password_prompt_uses_hidden_getpass_when_available(monkeypatch, capsys):
    monkeypatch.setattr(create_committee_user, "getpass", lambda _prompt: "secret-password")
    monkeypatch.setattr(
        builtins,
        "input",
        lambda _prompt: pytest.fail("visible input must not be used when getpass succeeds"),
    )

    password = create_committee_user.prompt_password("Password: ")

    assert password == "secret-password"
    assert capsys.readouterr().err == ""


def test_password_prompt_warns_and_uses_visible_input_if_getpass_is_unavailable(monkeypatch, capsys):
    def unavailable(_prompt):
        raise GetPassWarning("terminal echo control unavailable")

    monkeypatch.setattr(create_committee_user, "getpass", unavailable)
    monkeypatch.setattr(builtins, "input", lambda _prompt: "visible-password")

    password = create_committee_user.prompt_password("Password: ")

    assert password == "visible-password"
    captured = capsys.readouterr()
    assert "password will be visible while typing" in captured.err
    assert "visible-password" not in captured.out + captured.err
