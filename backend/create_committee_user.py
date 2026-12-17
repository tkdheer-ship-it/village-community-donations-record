"""Provision committee accounts from a trusted local administrative shell."""

import argparse
import sys
import warnings
from getpass import GetPassWarning, getpass

from sqlalchemy import select

from backend.db import SessionLocal
from backend.models import CommitteeUser
from backend.security import hash_password


def prompt_password(prompt: str) -> str:
    """Read a password without echo where supported, otherwise warn and use input."""
    try:
        # Turn getpass's warning into an exception so its silent internal fallback
        # cannot read the password before the user sees our explicit warning.
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            return getpass(prompt)
    except (GetPassWarning, OSError):
        print(
            "WARNING: Hidden password input is unavailable; the password will be visible while typing.",
            file=sys.stderr,
        )
        return input(prompt)


def validate_passwords(password: str, confirmation: str) -> None:
    """Reject short or unconfirmed passwords without disclosing their values."""
    if len(password) < 12 or password != confirmation:
        raise ValueError("Passwords must match and contain at least 12 characters.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    parser.add_argument("--role", choices=("admin", "committee"), default="committee")
    args = parser.parse_args()
    password = prompt_password("New password (minimum 12 characters): ")
    confirmation = prompt_password("Confirm password: ")
    try:
        validate_passwords(password, confirmation)
    except ValueError as error:
        parser.error(str(error))

    with SessionLocal.begin() as session:
        existing = session.scalar(select(CommitteeUser).where(CommitteeUser.username == args.username))
        if existing is not None:
            parser.error("That username already exists.")
        session.add(
            CommitteeUser(username=args.username, password_hash=hash_password(password), role=args.role)
        )
    print(f"Created {args.role} account: {args.username}")


if __name__ == "__main__":
    main()
