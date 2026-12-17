"""Patient management business operations and audit logging."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import AuditLog, CommitteeUser, Patient
from backend.schemas import PatientCreate, PatientUpdate


def _audit(db: Session, user_id: int, action: str, patient_id: int) -> None:
    db.add(
        AuditLog(
            committee_user_id=user_id,
            action=action,
            entity_type="patient",
            entity_id=patient_id,
        )
    )


def register_patient(db: Session, user: CommitteeUser, data: PatientCreate) -> Patient:
    patient = Patient(
        display_name=data.display_name,
        internal_notes=data.internal_notes,
        publication_consent=data.publication_consent,
        created_by=user.id,
        updated_by=None,
    )
    db.add(patient)
    try:
        db.flush()
        _audit(db, user.id, "patient.registered", patient.id)
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        raise
    return patient


def update_patient(
    db: Session, user: CommitteeUser, patient: Patient, data: PatientUpdate
) -> Patient:
    changes = data.model_dump(exclude_unset=True)
    consent_changed = "publication_consent" in changes and changes["publication_consent"] != patient.publication_consent
    for field, value in changes.items():
        setattr(patient, field, value)
    patient.updated_by = user.id
    try:
        db.flush()
        _audit(db, user.id, "patient.updated", patient.id)
        if consent_changed:
            _audit(db, user.id, "patient.consent_changed", patient.id)
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        raise
    return patient


def set_patient_status(db: Session, user: CommitteeUser, patient: Patient, is_active: bool) -> Patient:
    if patient.is_active != is_active:
        patient.is_active = is_active
        patient.updated_by = user.id
        action = "patient.activated" if is_active else "patient.deactivated"
        try:
            db.flush()
            _audit(db, user.id, action, patient.id)
            db.commit()
            db.refresh(patient)
        except Exception:
            db.rollback()
            raise
    return patient


def get_patient_or_none(db: Session, patient_id: int) -> Patient | None:
    return db.scalar(select(Patient).where(Patient.id == patient_id))
