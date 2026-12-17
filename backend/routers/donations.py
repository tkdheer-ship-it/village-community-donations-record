"""Public confirmed-donation views and committee donation workflows."""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Path, Query, status
from sqlalchemy import func, select

from backend.dependencies import CurrentUser, DbSession
from backend.models import Donation, Patient
from backend.schemas import (
    CashDonationCreate,
    CommitteeDonationPage,
    CommitteeDonationResponse,
    DemoPaymentResponse,
    OnlineDonationCreate,
    PublicDonationItem,
    PublicDonationPage,
    PublicPatientDonationHistory,
)
from backend.services.donations import (
    complete_online_demo_donation,
    confirm_cash_donation,
    create_online_demo_donation,
    record_cash_donation,
)

public_router = APIRouter(prefix="/public/donations", tags=["public donations"])
public_patient_router = APIRouter(prefix="/public/patients", tags=["public patient donations"])
committee_router = APIRouter(prefix="/committee/donations", tags=["committee donations"])
PatientId = Annotated[int, Path(gt=0)]
DonationId = Annotated[int, Path(gt=0)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")]


def _public_donation_item(donation: Donation, patient_name: str) -> PublicDonationItem:
    return PublicDonationItem(
        id=donation.id,
        patient_id=donation.patient_id,
        patient_display_name=patient_name,
        donor_name=donation.donor_name,
        amount_paise=donation.amount_paise,
        payment_method=donation.payment_method,
        receipt_code=donation.receipt_code,
        created_at=donation.created_at,
    )


def _committee_donation_response(donation: Donation, patient_name: str) -> CommitteeDonationResponse:
    return CommitteeDonationResponse(
        id=donation.id,
        patient_id=donation.patient_id,
        patient_display_name=patient_name,
        donor_name=donation.donor_name,
        amount_paise=donation.amount_paise,
        payment_method=donation.payment_method,
        payment_status=donation.payment_status,
        receipt_code=donation.receipt_code,
        transaction_ref=donation.transaction_ref,
        created_at=donation.created_at,
        created_by=donation.created_by,
        confirmed_at=donation.confirmed_at,
        confirmed_by=donation.confirmed_by,
        completed_at=donation.completed_at,
        completed_by=donation.completed_by,
    )


@public_router.get("", response_model=PublicDonationPage)
def list_public_donations(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PublicDonationPage:
    filters = (
        Donation.counts_toward_total.is_(True),
        Patient.is_active.is_(True),
        Patient.publication_consent.is_(True),
    )
    total = db.scalar(select(func.count(Donation.id)).join(Patient).where(*filters)) or 0
    rows = db.execute(
        select(Donation, Patient.display_name)
        .join(Patient)
        .where(*filters)
        .order_by(Donation.created_at.desc(), Donation.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return PublicDonationPage(
        items=[_public_donation_item(donation, name) for donation, name in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@public_patient_router.get("/{patient_id}/donations", response_model=PublicPatientDonationHistory)
def list_patient_public_donations(
    patient_id: PatientId,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PublicPatientDonationHistory:
    patient = db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            Patient.is_active.is_(True),
            Patient.publication_consent.is_(True),
        )
    )
    if patient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    total_paise = db.scalar(
        select(func.coalesce(func.sum(Donation.amount_paise), 0)).where(
            Donation.patient_id == patient_id,
            Donation.counts_toward_total.is_(True),
        )
    )
    donations = db.execute(
        select(Donation)
        .where(Donation.patient_id == patient_id, Donation.counts_toward_total.is_(True))
        .order_by(Donation.created_at.desc(), Donation.id.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()
    return PublicPatientDonationHistory(
        patient_id=patient.id,
        patient_display_name=patient.display_name,
        total_donations_paise=int(total_paise or 0),
        items=[_public_donation_item(donation, patient.display_name) for donation in donations],
    )


@committee_router.post("", response_model=CommitteeDonationResponse, status_code=status.HTTP_201_CREATED)
def create_cash_donation(
    data: CashDonationCreate, db: DbSession, user: CurrentUser, idempotency_key: IdempotencyKey
) -> CommitteeDonationResponse:
    donation = record_cash_donation(db, user, data, idempotency_key)
    return _committee_donation_response(donation, donation.patient.display_name)


@committee_router.post(
    "/{donation_id}/confirm-cash", response_model=CommitteeDonationResponse
)
def confirm_cash(
    donation_id: DonationId, db: DbSession, user: CurrentUser
) -> CommitteeDonationResponse:
    donation = confirm_cash_donation(db, user, donation_id)
    return _committee_donation_response(donation, donation.patient.display_name)


@committee_router.post(
    "/online-demo", response_model=DemoPaymentResponse, status_code=status.HTTP_201_CREATED
)
def create_online_demo(
    data: OnlineDonationCreate, db: DbSession, user: CurrentUser, idempotency_key: IdempotencyKey
) -> DemoPaymentResponse:
    donation = create_online_demo_donation(db, user, data, idempotency_key)
    return DemoPaymentResponse(
        **_committee_donation_response(donation, donation.patient.display_name).model_dump()
    )


@committee_router.post(
    "/online-demo/{donation_id}/complete", response_model=DemoPaymentResponse
)
def complete_online_demo(
    donation_id: DonationId, db: DbSession, user: CurrentUser
) -> DemoPaymentResponse:
    donation = complete_online_demo_donation(db, user, donation_id)
    return DemoPaymentResponse(
        **_committee_donation_response(donation, donation.patient.display_name).model_dump()
    )


@committee_router.get("", response_model=CommitteeDonationPage)
def list_committee_donations(
    db: DbSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    patient_id: Annotated[int | None, Query(gt=0)] = None,
    payment_method: Annotated[str | None, Query(pattern="^(CASH|ONLINE)$")] = None,
    payment_status: Annotated[str | None, Query(pattern="^(PENDING|SUCCESS|FAILED)$")] = None,
) -> CommitteeDonationPage:
    filters = []
    if patient_id is not None:
        filters.append(Donation.patient_id == patient_id)
    if payment_method:
        filters.append(Donation.payment_method == payment_method)
    if payment_status:
        filters.append(Donation.payment_status == payment_status)
    total = db.scalar(select(func.count(Donation.id)).where(*filters)) or 0
    rows = db.execute(
        select(Donation, Patient.display_name)
        .join(Patient)
        .where(*filters)
        .order_by(Donation.created_at.desc(), Donation.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return CommitteeDonationPage(
        items=[_committee_donation_response(donation, name) for donation, name in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@committee_router.get("/by-idempotency-key/{idempotency_key}", response_model=CommitteeDonationResponse)
def get_donation_by_idempotency_key(
    idempotency_key: Annotated[str, Path(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")],
    db: DbSession,
    user: CurrentUser,
) -> CommitteeDonationResponse:
    row = db.execute(
        select(Donation, Patient.display_name)
        .join(Patient)
        .where(Donation.created_by == user.id, Donation.idempotency_key == idempotency_key)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    donation, patient_name = row
    return _committee_donation_response(donation, patient_name)


@committee_router.get("/{donation_id}", response_model=CommitteeDonationResponse)
def get_committee_donation(
    donation_id: DonationId, db: DbSession, user: CurrentUser
) -> CommitteeDonationResponse:
    row = db.execute(
        select(Donation, Patient.display_name)
        .join(Patient)
        .where(Donation.id == donation_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    donation, patient_name = row
    return _committee_donation_response(donation, patient_name)
