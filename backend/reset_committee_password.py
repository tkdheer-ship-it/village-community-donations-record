"""Reset an existing committee account password from a trusted local shell."""

import argparse

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.create_committee_user import prompt_password, validate_passwords
from backend.db import SessionLocal
from backend.models import CommitteeUser
from backend.security import hash_password


class CommitteeUserNotFoundError(LookupError):
    """Raised when a password reset targets no existing committee account."""


def reset_existing_password(
    username: str,
    password: str,
    confirmation: str,
    *,
    session_factory: sessionmaker | None = None,
) -> None:
    """Validate and transactionally update only an existing user's password hash."""
    validate_passwords(password, confirmation)
    factory = session_factory or SessionLocal
    with factory.begin() as session:
        user = session.scalar(select(CommitteeUser).where(CommitteeUser.username == username))
        if user is None:
            raise CommitteeUserNotFoundError("No committee account exists with that username.")
        user.password_hash = hash_password(password)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", required=True)
    args = parser.parse_args()

    password = prompt_password("New password (minimum 12 characters): ")
    confirmation = prompt_password("Confirm password: ")
    try:
        reset_existing_password(args.username, password, confirmation)
    except (CommitteeUserNotFoundError, ValueError) as error:
        parser.error(str(error))

    print(f"Password reset for committee account: {args.username}")


if __name__ == "__main__":
    main()
