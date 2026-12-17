"""Fund balance calculation and concurrency-safe distribution recording."""

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models import AuditLog, CommitteeUser, Donation, Distribution, Patient
from backend.schemas import DistributionCreate


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def calculate_fund_balance(db: Session, patient_id: int) -> tuple[int, int, int]:
    """Return confirmed donations, recorded distributions, and remaining paise."""
    confirmed = db.scalar(
        select(func.coalesce(func.sum(Donation.amount_paise), 0)).where(
            Donation.patient_id == patient_id,
            Donation.counts_toward_total.is_(True),
        )
    )
    distributed = db.scalar(
        select(func.coalesce(func.sum(Distribution.amount_paise), 0)).where(
            Distribution.patient_id == patient_id
        )
    )
    confirmed_total = int(confirmed or 0)
    distribution_total = int(distributed or 0)
    return confirmed_total, distribution_total, confirmed_total - distribution_total


def _audit_distribution(db: Session, user_id: int, distribution_id: int) -> None:
    db.add(
        AuditLog(
            committee_user_id=user_id,
            action="distribution.recorded",
            entity_type="distribution",
            entity_id=distribution_id,
        )
    )


def record_distribution(db: Session, user: CommitteeUser, data: DistributionCreate) -> Distribution:
    """Lock the patient row, validate current funds, and atomically record and audit the distribution."""
    patient = db.scalar(
        select(Patient).where(Patient.id == data.patient_id).with_for_update()
    )
    if patient is None:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    if not patient.is_active:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot distribute funds to an inactive patient.")

    _confirmed, _distributed, available = calculate_fund_balance(db, patient.id)
    if data.amount_paise > available:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Distribution exceeds the available recorded balance.",
                "available_balance_paise": available,
            },
        )

    distribution = Distribution(
        patient_id=patient.id,
        amount_paise=data.amount_paise,
        recipient=data.recipient,
        note=data.note,
        created_at=utc_now(),
        created_by=user.id,
    )
    db.add(distribution)
    try:
        db.flush()
        _audit_distribution(db, user.id, distribution.id)
        db.commit()
        db.refresh(distribution)
    except Exception:
        db.rollback()
        raise
    return distribution
