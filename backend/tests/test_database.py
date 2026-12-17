from datetime import timezone

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from backend.models import CommitteeUser, Donation, Distribution, Patient


def seed_user_patient(session):
    user = CommitteeUser(username="committee", password_hash="hashed-test-password")
    session.add(user)
    session.flush()
    patient = Patient(display_name="Sample Patient", created_by=user.id)
    session.add(patient)
    session.flush()
    return user, patient


def test_database_connects_and_creates_models(db_session):
    assert db_session.execute(text("SELECT 1")).scalar_one() == 1
    assert {"committee_users", "patients", "donations", "distributions", "audit_logs"}.issubset(
        set(db_session.get_bind().dialect.get_table_names(db_session.connection()))
    )


def test_username_is_unique(db_session):
    db_session.add_all([
        CommitteeUser(username="same", password_hash="hash1"),
        CommitteeUser(username="same", password_hash="hash2"),
    ])
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_receipt_code_is_unique(db_session):
    user, patient = seed_user_patient(db_session)
    db_session.add_all([
        Donation(patient_id=patient.id, donor_name="Donor A", amount_paise=100,
                 payment_method="CASH", payment_status="SUCCESS", receipt_code="R-1", created_by=user.id),
        Donation(patient_id=patient.id, donor_name="Donor B", amount_paise=200,
                 payment_method="CASH", payment_status="SUCCESS", receipt_code="R-1", created_by=user.id),
    ])
    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.parametrize("amount", [0, -1])
def test_donation_amount_must_be_positive(db_session, amount):
    user, patient = seed_user_patient(db_session)
    db_session.add(Donation(patient_id=patient.id, donor_name="Donor", amount_paise=amount,
                            payment_method="CASH", payment_status="SUCCESS", receipt_code="R-test",
                            created_by=user.id))
    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.parametrize("amount", [0, -1])
def test_distribution_amount_must_be_positive(db_session, amount):
    user, patient = seed_user_patient(db_session)
    db_session.add(Distribution(patient_id=patient.id, amount_paise=amount,
                                recipient="Sample Recipient", created_by=user.id))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_foreign_keys_and_patient_donation_relationship(db_session):
    user, patient = seed_user_patient(db_session)
    donation = Donation(patient_id=patient.id, donor_name="Donor", amount_paise=500,
                       payment_method="CASH", payment_status="SUCCESS", receipt_code="R-2",
                       created_by=user.id)
    db_session.add(donation)
    db_session.commit()
    db_session.refresh(patient)
    assert patient.donations[0].receipt_code == "R-2"

    db_session.add(Donation(patient_id=9999, donor_name="Donor", amount_paise=500,
                            payment_method="CASH", payment_status="SUCCESS", receipt_code="R-3",
                            created_by=user.id))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_created_timestamps_are_backend_generated_utc(db_session):
    user, patient = seed_user_patient(db_session)
    donation = Donation(patient_id=patient.id, donor_name="Donor", amount_paise=100,
                        payment_method="CASH", payment_status="SUCCESS", receipt_code="R-utc",
                        created_by=user.id)
    db_session.add(donation)
    db_session.flush()
    assert donation.created_at.tzinfo == timezone.utc


def test_successful_donation_total_excludes_pending_and_failed(db_session):
    user, patient = seed_user_patient(db_session)
    db_session.add_all([
        Donation(patient_id=patient.id, donor_name="A", amount_paise=1000, payment_method="CASH",
                 payment_status="SUCCESS", receipt_code="R-s", created_by=user.id),
        Donation(patient_id=patient.id, donor_name="B", amount_paise=2000, payment_method="ONLINE",
                 payment_status="PENDING", receipt_code="R-p", created_by=user.id),
        Donation(patient_id=patient.id, donor_name="C", amount_paise=3000, payment_method="ONLINE",
                 payment_status="FAILED", receipt_code="R-f", created_by=user.id),
    ])
    db_session.commit()
    total = db_session.scalar(
        select(func.coalesce(func.sum(Donation.amount_paise), 0)).where(
            Donation.patient_id == patient.id,
            Donation.payment_status == "SUCCESS",
        )
    )
    assert total == 1000
