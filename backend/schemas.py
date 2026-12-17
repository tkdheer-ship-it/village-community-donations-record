"""Pydantic schemas for authentication responses and requests."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value: str) -> str:
        return value.strip()


class CommitteeUserResponse(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: CommitteeUserResponse


class PatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str = Field(min_length=1, max_length=120)
    internal_notes: str | None = Field(default=None, max_length=4000)
    publication_consent: StrictBool

    @field_validator("display_name")
    @classmethod
    def clean_display_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Display name cannot be empty.")
        return value

    @field_validator("internal_notes")
    @classmethod
    def clean_internal_notes(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None


class PatientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    internal_notes: str | None = Field(default=None, max_length=4000)
    publication_consent: StrictBool | None = None

    @model_validator(mode="after")
    def require_permitted_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one permitted field must be supplied.")
        if "display_name" in self.model_fields_set:
            if self.display_name is None or not self.display_name.strip():
                raise ValueError("Display name cannot be empty.")
            self.display_name = self.display_name.strip()
        if "publication_consent" in self.model_fields_set and self.publication_consent is None:
            raise ValueError("Publication consent must be true or false.")
        if self.internal_notes is not None:
            self.internal_notes = self.internal_notes.strip() or None
        return self


class PatientStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: StrictBool


class CommitteePatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
    is_active: bool
    publication_consent: bool
    internal_notes: str | None
    created_at: datetime
    updated_at: datetime
    created_by: int
    updated_by: int | None


class PublicDonationResponse(BaseModel):
    id: int
    donor_name: str
    amount_paise: int
    payment_method: str
    receipt_code: str
    created_at: datetime


class PublicPatientSummary(BaseModel):
    id: int
    display_name: str
    registered_at: datetime
    total_donations_paise: int


class PublicPatientDetail(PublicPatientSummary):
    donations: list[PublicDonationResponse]


class CommitteePatientPage(BaseModel):
    items: list[CommitteePatientResponse]
    total: int
    limit: int
    offset: int


class PublicPatientPage(BaseModel):
    items: list[PublicPatientSummary]
    total: int
    limit: int
    offset: int


class CashDonationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0, strict=True)
    donor_name: str = Field(min_length=1, max_length=120)
    amount_paise: int = Field(gt=0, le=9_223_372_036_854_775_807, strict=True)
    payment_method: Literal["CASH"]

    @field_validator("donor_name")
    @classmethod
    def clean_donor_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Donor name cannot be empty.")
        return value


class OnlineDonationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0, strict=True)
    donor_name: str = Field(min_length=1, max_length=120)
    amount_paise: int = Field(gt=0, le=9_223_372_036_854_775_807, strict=True)

    @field_validator("donor_name")
    @classmethod
    def clean_donor_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Donor name cannot be empty.")
        return value


class CommitteeDonationResponse(BaseModel):
    id: int
    patient_id: int
    patient_display_name: str
    donor_name: str
    amount_paise: int
    payment_method: str
    payment_status: str
    receipt_code: str
    transaction_ref: str | None
    created_at: datetime
    created_by: int
    confirmed_at: datetime | None
    confirmed_by: int | None
    completed_at: datetime | None
    completed_by: int | None


class CommitteeDonationPage(BaseModel):
    items: list[CommitteeDonationResponse]
    total: int
    limit: int
    offset: int


class PublicDonationItem(BaseModel):
    id: int
    patient_id: int
    patient_display_name: str
    donor_name: str
    amount_paise: int
    payment_method: str
    receipt_code: str
    created_at: datetime


class PublicDonationPage(BaseModel):
    items: list[PublicDonationItem]
    total: int
    limit: int
    offset: int


class PublicPatientDonationHistory(BaseModel):
    patient_id: int
    patient_display_name: str
    total_donations_paise: int
    items: list[PublicDonationItem]


class DemoPaymentResponse(CommitteeDonationResponse):
    simulation_notice: str = "Demonstration only. No real money was transferred."


class DistributionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(gt=0, strict=True)
    amount_paise: int = Field(gt=0, le=9_223_372_036_854_775_807, strict=True)
    recipient: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("recipient")
    @classmethod
    def clean_recipient(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Recipient name cannot be empty.")
        return value

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class DistributionResponse(BaseModel):
    id: int
    patient_id: int
    patient_display_name: str
    amount_paise: int
    recipient: str
    note: str | None
    created_at: datetime
    created_by: int


class DistributionPage(BaseModel):
    items: list[DistributionResponse]
    total: int
    limit: int
    offset: int


class FundSummaryFields(BaseModel):
    patient_id: int
    patient_display_name: str
    confirmed_donations_paise: int
    recorded_distributions_paise: int
    available_balance_paise: int
    balance_notice: str = (
        "Recorded community donations and distributions only; this is not an independently verified bank or cash balance."
    )


class PublicFundSummary(FundSummaryFields):
    pass


class CommitteeFundSummary(FundSummaryFields):
    pass
