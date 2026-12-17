"""Public patient directory and authenticated committee patient management."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from sqlalchemy import func, select

from backend.dependencies import CurrentUser, DbSession
from backend.models import Donation, Patient
from backend.schemas import (
    CommitteePatientPage,
    CommitteePatientResponse,
    PatientCreate,
    PatientStatusUpdate,
    PatientUpdate,
    PublicDonationResponse,
    PublicPatientDetail,
    PublicPatientPage,
    PublicPatientSummary,
)
from backend.services.patients import (
    get_patient_or_none,
    register_patient,
    set_patient_status,
    update_patient,
)

public_router = APIRouter(prefix="/public/patients", tags=["public patients"])
committee_router = APIRouter(prefix="/committee/patients", tags=["committee patients"])
PatientId = Annotated[int, Path(gt=0)]


def _visibility_filters(search: str | None):
    filters = [Patient.is_active.is_(True), Patient.publication_consent.is_(True)]
    cleaned_search = (search or "").strip()
    if cleaned_search:
        filters.append(Patient.display_name.ilike(f"%{cleaned_search}%"))
    return filters


def _successful_totals_subquery():
    return (
        select(
            Donation.patient_id.label("patient_id"),
            func.sum(Donation.amount_paise).label("total_paise"),
        )
        .where(Donation.counts_toward_total.is_(True))
        .group_by(Donation.patient_id)
        .subquery()
    )


@public_router.get("", response_model=PublicPatientPage)
def list_public_patients(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> PublicPatientPage:
    filters = _visibility_filters(search)
    totals = _successful_totals_subquery()
    total = db.scalar(select(func.count(Patient.id)).where(*filters)) or 0
    rows = db.execute(
        select(Patient, func.coalesce(totals.c.total_paise, 0))
        .outerjoin(totals, totals.c.patient_id == Patient.id)
        .where(*filters)
        .order_by(Patient.created_at.desc(), Patient.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    items = [
        PublicPatientSummary(
            id=patient.id,
            display_name=patient.display_name,
            registered_at=patient.created_at,
            total_donations_paise=int(total_paise),
        )
        for patient, total_paise in rows
    ]
    return PublicPatientPage(items=items, total=total, limit=limit, offset=offset)


@public_router.get("/{patient_id}", response_model=PublicPatientDetail)
def get_public_patient(patient_id: PatientId, db: DbSession) -> PublicPatientDetail:
    patient = db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            Patient.is_active.is_(True),
            Patient.publication_consent.is_(True),
        )
    )
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    donations = list(
        db.scalars(
            select(Donation)
            .where(Donation.patient_id == patient.id, Donation.counts_toward_total.is_(True))
            .order_by(Donation.created_at.desc(), Donation.id.desc())
        )
    )
    donation_responses = [
        PublicDonationResponse(
            id=donation.id,
            donor_name=donation.donor_name,
            amount_paise=donation.amount_paise,
            payment_method=donation.payment_method,
            receipt_code=donation.receipt_code,
            created_at=donation.created_at,
        )
        for donation in donations
    ]
    return PublicPatientDetail(
        id=patient.id,
        display_name=patient.display_name,
        registered_at=patient.created_at,
        total_donations_paise=sum(item.amount_paise for item in donations),
        donations=donation_responses,
    )


@committee_router.post("", response_model=CommitteePatientResponse, status_code=status.HTTP_201_CREATED)
def create_patient(data: PatientCreate, db: DbSession, user: CurrentUser) -> CommitteePatientResponse:
    patient = register_patient(db, user, data)
    return CommitteePatientResponse.model_validate(patient)


@committee_router.get("", response_model=CommitteePatientPage)
def list_committee_patients(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=120)] = None,
) -> CommitteePatientPage:
    filters = []
    cleaned_search = (search or "").strip()
    if cleaned_search:
        filters.append(Patient.display_name.ilike(f"%{cleaned_search}%"))
    total = db.scalar(select(func.count(Patient.id)).where(*filters)) or 0
    patients = db.scalars(
        select(Patient)
        .where(*filters)
        .order_by(Patient.created_at.desc(), Patient.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return CommitteePatientPage(
        items=[CommitteePatientResponse.model_validate(patient) for patient in patients],
        total=total,
        limit=limit,
        offset=offset,
    )


@committee_router.get("/{patient_id}", response_model=CommitteePatientResponse)
def get_committee_patient(patient_id: PatientId, db: DbSession, user: CurrentUser) -> CommitteePatientResponse:
    patient = get_patient_or_none(db, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return CommitteePatientResponse.model_validate(patient)


@committee_router.patch("/{patient_id}", response_model=CommitteePatientResponse)
def patch_committee_patient(
    patient_id: PatientId,
    data: PatientUpdate,
    db: DbSession,
    user: CurrentUser,
) -> CommitteePatientResponse:
    patient = get_patient_or_none(db, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return CommitteePatientResponse.model_validate(update_patient(db, user, patient, data))


@committee_router.patch("/{patient_id}/status", response_model=CommitteePatientResponse)
def patch_committee_patient_status(
    patient_id: PatientId,
    data: PatientStatusUpdate,
    db: DbSession,
    user: CurrentUser,
) -> CommitteePatientResponse:
    patient = get_patient_or_none(db, patient_id)
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return CommitteePatientResponse.model_validate(set_patient_status(db, user, patient, data.is_active))
