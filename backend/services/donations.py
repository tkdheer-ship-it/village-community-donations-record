"""Transactional donation recording, cash confirmation, and demo payment simulation."""

import secrets
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.models import AuditLog, CommitteeUser, Donation, Patient
from backend.schemas import CashDonationCreate, OnlineDonationCreate


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db: Session, user_id: int, action: str, donation_id: int) -> None:
    db.add(
        AuditLog(
            committee_user_id=user_id,
            action=action,
            entity_type="donation",
            entity_id=donation_id,
        )
    )


def _get_active_patient(db: Session, patient_id: int) -> Patient:
    patient = db.scalar(select(Patient).where(Patient.id == patient_id, Patient.is_active.is_(True)))
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active patient not found.")
    return patient


def _new_receipt_code() -> str:
    return f"VMH-{uuid4().hex[:16].upper()}"


def _find_idempotent_donation(db: Session, user: CommitteeUser, idempotency_key: str) -> Donation | None:
    return db.scalar(
        select(Donation).where(
            Donation.created_by == user.id,
            Donation.idempotency_key == idempotency_key,
        )
    )


def _existing_for_same_request(
    db: Session,
    user: CommitteeUser,
    idempotency_key: str,
    *,
    patient_id: int,
    donor_name: str,
    amount_paise: int,
    payment_method: str,
) -> Donation | None:
    existing = _find_idempotent_donation(db, user, idempotency_key)
    if existing is None:
        return None
    same_request = (
        existing.patient_id == patient_id
        and existing.donor_name == donor_name
        and existing.amount_paise == amount_paise
        and existing.payment_method == payment_method
    )
    if not same_request:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This idempotency key was already used for a different donation. Check the existing transaction.",
        )
    return existing


def _recover_idempotency_race(
    db: Session,
    user: CommitteeUser,
    idempotency_key: str,
    *,
    patient_id: int,
    donor_name: str,
    amount_paise: int,
    payment_method: str,
) -> Donation | None:
    db.rollback()
    existing = _existing_for_same_request(
        db,
        user,
        idempotency_key,
        patient_id=patient_id,
        donor_name=donor_name,
        amount_paise=amount_paise,
        payment_method=payment_method,
    )
    return existing


def record_cash_donation(
    db: Session, user: CommitteeUser, data: CashDonationCreate, idempotency_key: str
) -> Donation:
    existing = _existing_for_same_request(
        db, user, idempotency_key,
        patient_id=data.patient_id,
        donor_name=data.donor_name,
        amount_paise=data.amount_paise,
        payment_method="CASH",
    )
    if existing is not None:
        return existing
    patient = _get_active_patient(db, data.patient_id)
    donation = Donation(
        patient_id=patient.id,
        donor_name=data.donor_name,
        amount_paise=data.amount_paise,
        payment_method="CASH",
        payment_status="PENDING",
        receipt_code=_new_receipt_code(),
        created_by=user.id,
        idempotency_key=idempotency_key,
    )
    db.add(donation)
    try:
        db.flush()
        _audit(db, user.id, "donation.cash_recorded", donation.id)
        db.commit()
        db.refresh(donation)
    except IntegrityError as error:
        existing = _recover_idempotency_race(
            db, user, idempotency_key,
            patient_id=data.patient_id,
            donor_name=data.donor_name,
            amount_paise=data.amount_paise,
            payment_method="CASH",
        )
        if existing is None:
            raise error
        return existing
    except Exception:
        db.rollback()
        raise
    return donation


def create_online_demo_donation(
    db: Session, user: CommitteeUser, data: OnlineDonationCreate, idempotency_key: str
) -> Donation:
    existing = _existing_for_same_request(
        db, user, idempotency_key,
        patient_id=data.patient_id,
        donor_name=data.donor_name,
        amount_paise=data.amount_paise,
        payment_method="ONLINE",
    )
    if existing is not None:
        return existing
    patient = _get_active_patient(db, data.patient_id)
    donation = Donation(
        patient_id=patient.id,
        donor_name=data.donor_name,
        amount_paise=data.amount_paise,
        payment_method="ONLINE",
        payment_status="PENDING",
        receipt_code=_new_receipt_code(),
        transaction_ref=f"DEMO-{uuid4().hex.upper()}",
        created_by=user.id,
        idempotency_key=idempotency_key,
    )
    db.add(donation)
    try:
        db.flush()
        _audit(db, user.id, "donation.online_demo_started", donation.id)
        db.commit()
        db.refresh(donation)
    except IntegrityError as error:
        existing = _recover_idempotency_race(
            db, user, idempotency_key,
            patient_id=data.patient_id,
            donor_name=data.donor_name,
            amount_paise=data.amount_paise,
            payment_method="ONLINE",
        )
        if existing is None:
            raise error
        return existing
    except Exception:
        db.rollback()
        raise
    return donation


def _lock_pending_donation(db: Session, donation_id: int, payment_method: str) -> Donation:
    donation = db.scalar(select(Donation).where(Donation.id == donation_id).with_for_update())
    if donation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    if donation.payment_method != payment_method:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Donation payment method does not match.")
    if donation.payment_status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Donation has already been completed.")
    return donation


def confirm_cash_donation(db: Session, user: CommitteeUser, donation_id: int) -> Donation:
    donation = _lock_pending_donation(db, donation_id, "CASH")
    now = utc_now()
    donation.payment_status = "SUCCESS"
    donation.confirmed_at = now
    donation.confirmed_by = user.id
    donation.completed_at = now
    donation.completed_by = user.id
    try:
        db.flush()
        _audit(db, user.id, "donation.cash_confirmed", donation.id)
        db.commit()
        db.refresh(donation)
    except Exception:
        db.rollback()
        raise
    return donation


def simulate_demo_payment() -> bool:
    """Return a server-generated demonstration outcome; it never contacts a payment provider."""
    return bool(secrets.randbelow(2))


def complete_online_demo_donation(db: Session, user: CommitteeUser, donation_id: int) -> Donation:
    donation = _lock_pending_donation(db, donation_id, "ONLINE")
    succeeded = simulate_demo_payment()
    donation.payment_status = "SUCCESS" if succeeded else "FAILED"
    donation.completed_at = utc_now()
    donation.completed_by = user.id
    try:
        db.flush()
        _audit(db, user.id, "donation.online_demo_succeeded" if succeeded else "donation.online_demo_failed", donation.id)
        db.commit()
        db.refresh(donation)
    except Exception:
        db.rollback()
        raise
    return donation
