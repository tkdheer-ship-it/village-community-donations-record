import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.models import AuditLog, CommitteeUser, Patient
from backend.reset_committee_password import (
    CommitteeUserNotFoundError,
    reset_existing_password,
)
from backend.security import hash_password, verify_password


def test_password_reset_commits_only_password_hash(db_session):
    user = CommitteeUser(
        username="reset-admin",
        password_hash=hash_password("old-valid-password"),
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    patient = Patient(display_name="Unchanged patient", created_by=user.id)
    audit = AuditLog(
        committee_user_id=user.id,
        action="test.existing",
        entity_type="patient",
        entity_id=1,
    )
    db_session.add_all((patient, audit))
    db_session.commit()
    original_created_at = user.created_at
    factory = sessionmaker(bind=db_session.bind, expire_on_commit=False)

    reset_existing_password(
        user.username,
        "new-valid-password",
        "new-valid-password",
        session_factory=factory,
    )

    db_session.refresh(user)
    assert verify_password("new-valid-password", user.password_hash)
    assert not verify_password("old-valid-password", user.password_hash)
    assert user.role == "admin"
    assert user.is_active is True
    assert user.created_at == original_created_at
    assert db_session.scalar(select(Patient).where(Patient.id == patient.id)).display_name == "Unchanged patient"
    assert db_session.scalar(select(AuditLog).where(AuditLog.id == audit.id)).action == "test.existing"


def test_password_reset_rejects_nonexistent_username_without_changes(db_session):
    factory = sessionmaker(bind=db_session.bind, expire_on_commit=False)
    with pytest.raises(CommitteeUserNotFoundError, match="No committee account exists"):
        reset_existing_password(
            "missing-admin",
            "new-valid-password",
            "new-valid-password",
            session_factory=factory,
        )


def test_password_reset_rejects_password_shorter_than_12_characters(db_session):
    factory = sessionmaker(bind=db_session.bind, expire_on_commit=False)
    with pytest.raises(ValueError, match="at least 12 characters"):
        reset_existing_password(
            "reset-admin",
            "short",
            "short",
            session_factory=factory,
        )


def test_password_reset_rejects_mismatched_confirmation(db_session):
    factory = sessionmaker(bind=db_session.bind, expire_on_commit=False)
    with pytest.raises(ValueError, match="Passwords must match"):
        reset_existing_password(
            "reset-admin",
            "new-valid-password",
            "different-valid-password",
            session_factory=factory,
        )
