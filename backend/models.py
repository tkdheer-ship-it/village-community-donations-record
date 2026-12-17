"""Database models for users, patients, donations, distributions, and audit events."""

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    func,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy import and_, or_

from backend.db import Base


def utc_now() -> datetime:
    """Return an aware UTC timestamp for backend-generated record times."""
    return datetime.now(timezone.utc)


class CommitteeUser(Base):
    __tablename__ = "committee_users"
    __table_args__ = (
        UniqueConstraint("username", name="uq_committee_users_username"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="committee", server_default="committee")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    patients: Mapped[list["Patient"]] = relationship(back_populates="creator", foreign_keys="Patient.created_by")
    donations: Mapped[list["Donation"]] = relationship(back_populates="creator", foreign_keys="Donation.created_by")
    distributions: Mapped[list["Distribution"]] = relationship(back_populates="creator")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="committee_user")


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (
        Index("ix_patients_is_active_created_at", "is_active", "created_at"),
        Index("ix_patients_public_visibility", "is_active", "publication_consent", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    created_by: Mapped[int] = mapped_column(ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=False)
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    publication_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )
    updated_by: Mapped[int | None] = mapped_column(
        ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=True
    )

    creator: Mapped[CommitteeUser] = relationship(back_populates="patients", foreign_keys=[created_by])
    last_editor: Mapped[CommitteeUser | None] = relationship(foreign_keys=[updated_by])
    donations: Mapped[list["Donation"]] = relationship(back_populates="patient")
    distributions: Mapped[list["Distribution"]] = relationship(back_populates="patient")


class Donation(Base):
    __tablename__ = "donations"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_donations_amount_positive"),
        CheckConstraint("payment_method IN ('CASH', 'ONLINE')", name="ck_donations_payment_method"),
        CheckConstraint("payment_status IN ('PENDING', 'SUCCESS', 'FAILED')", name="ck_donations_payment_status"),
        UniqueConstraint("receipt_code", name="uq_donations_receipt_code"),
        UniqueConstraint("transaction_ref", name="uq_donations_transaction_ref"),
        UniqueConstraint("created_by", "idempotency_key", name="uq_donations_creator_idempotency_key"),
        Index("ix_donations_patient_status_created", "patient_id", "payment_status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False)
    donor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(20), nullable=False)
    receipt_code: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    created_by: Mapped[int] = mapped_column(ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    transaction_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed_by: Mapped[int | None] = mapped_column(
        ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by: Mapped[int | None] = mapped_column(
        ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=True
    )

    patient: Mapped[Patient] = relationship(back_populates="donations")
    creator: Mapped[CommitteeUser] = relationship(back_populates="donations", foreign_keys=[created_by])
    confirmer: Mapped[CommitteeUser | None] = relationship(foreign_keys=[confirmed_by])
    completer: Mapped[CommitteeUser | None] = relationship(foreign_keys=[completed_by])

    @hybrid_property
    def counts_toward_total(self) -> bool:
        """True only for completed online demos or cash with a recorded confirmation."""
        if self.payment_status != "SUCCESS":
            return False
        if self.payment_method == "CASH":
            return self.confirmed_at is not None
        if self.payment_method == "ONLINE":
            return self.completed_at is not None
        return False

    @counts_toward_total.expression
    def counts_toward_total(cls):
        return and_(
            cls.payment_status == "SUCCESS",
            or_(
                and_(cls.payment_method == "CASH", cls.confirmed_at.is_not(None)),
                and_(cls.payment_method == "ONLINE", cls.completed_at.is_not(None)),
            ),
        )


class Distribution(Base):
    __tablename__ = "distributions"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_distributions_amount_positive"),
        Index("ix_distributions_patient_created", "patient_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="RESTRICT"), nullable=False)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    recipient: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    created_by: Mapped[int] = mapped_column(ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=False)

    patient: Mapped[Patient] = relationship(back_populates="distributions")
    creator: Mapped[CommitteeUser] = relationship(back_populates="distributions")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_entity", "entity_type", "entity_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    committee_user_id: Mapped[int] = mapped_column(
        ForeignKey("committee_users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    committee_user: Mapped[CommitteeUser] = relationship(back_populates="audit_logs")
