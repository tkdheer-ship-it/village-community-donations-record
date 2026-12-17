"""Public fund summaries and authenticated distribution management."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from sqlalchemy import func, select

from backend.dependencies import CurrentUser, DbSession
from backend.models import Distribution, Patient
from backend.schemas import (
    CommitteeFundSummary,
    DistributionCreate,
    DistributionPage,
    DistributionResponse,
    PublicFundSummary,
)
from backend.services.distributions import calculate_fund_balance, record_distribution

public_patient_router = APIRouter(prefix="/public/patients", tags=["public fund summaries"])
committee_patient_router = APIRouter(prefix="/committee/patients", tags=["committee fund summaries"])
committee_router = APIRouter(prefix="/committee/distributions", tags=["committee distributions"])
PatientId = Annotated[int, Path(gt=0)]
DistributionId = Annotated[int, Path(gt=0)]


def _summary_fields(db: DbSession, patient: Patient) -> dict[str, int | str]:
    confirmed, distributed, available = calculate_fund_balance(db, patient.id)
    return {
        "patient_id": patient.id,
        "patient_display_name": patient.display_name,
        "confirmed_donations_paise": confirmed,
        "recorded_distributions_paise": distributed,
        "available_balance_paise": available,
    }


def _distribution_response(distribution: Distribution) -> DistributionResponse:
    return DistributionResponse(
        id=distribution.id,
        patient_id=distribution.patient_id,
        patient_display_name=distribution.patient.display_name,
        amount_paise=distribution.amount_paise,
        recipient=distribution.recipient,
        note=distribution.note,
        created_at=distribution.created_at,
        created_by=distribution.created_by,
    )


@public_patient_router.get("/{patient_id}/fund-summary", response_model=PublicFundSummary)
def get_public_fund_summary(patient_id: PatientId, db: DbSession) -> PublicFundSummary:
    patient = db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            Patient.is_active.is_(True),
            Patient.publication_consent.is_(True),
        )
    )
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return PublicFundSummary(**_summary_fields(db, patient))


@committee_patient_router.get("/{patient_id}/fund-summary", response_model=CommitteeFundSummary)
def get_committee_fund_summary(
    patient_id: PatientId, db: DbSession, user: CurrentUser
) -> CommitteeFundSummary:
    patient = db.scalar(select(Patient).where(Patient.id == patient_id))
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return CommitteeFundSummary(**_summary_fields(db, patient))


@committee_router.post("", response_model=DistributionResponse, status_code=status.HTTP_201_CREATED)
def create_distribution(
    data: DistributionCreate, db: DbSession, user: CurrentUser
) -> DistributionResponse:
    distribution = record_distribution(db, user, data)
    return _distribution_response(distribution)


@committee_router.get("", response_model=DistributionPage)
def list_distributions(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    patient_id: Annotated[int | None, Query(gt=0)] = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> DistributionPage:
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="from_date must not be after to_date.")

    filters = []
    if patient_id is not None:
        filters.append(Distribution.patient_id == patient_id)
    if from_date is not None:
        start_at = datetime.combine(from_date, time.min, tzinfo=timezone.utc)
        filters.append(Distribution.created_at >= start_at)
    if to_date is not None:
        end_at = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
        filters.append(Distribution.created_at < end_at)

    total = db.scalar(select(func.count(Distribution.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Distribution)
        .where(*filters)
        .order_by(Distribution.created_at.desc(), Distribution.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return DistributionPage(
        items=[_distribution_response(row) for row in rows], total=total, limit=limit, offset=offset
    )


@committee_router.get("/{distribution_id}", response_model=DistributionResponse)
def get_distribution(
    distribution_id: DistributionId, db: DbSession, user: CurrentUser
) -> DistributionResponse:
    distribution = db.scalar(select(Distribution).where(Distribution.id == distribution_id))
    if distribution is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Distribution not found.")
    return _distribution_response(distribution)
