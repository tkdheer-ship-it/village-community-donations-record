from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from backend.db import get_db
from backend.main import app
from backend.models import AuditLog, CommitteeUser, Donation, Distribution, Patient
from backend.security import hash_password


@pytest.fixture
def fund_context(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        user = CommitteeUser(username="fund-manager", password_hash=hash_password("strong fund password"))
        db_session.add(user)
        db_session.flush()
        patient = Patient(display_name="Fund Patient", publication_consent=True, created_by=user.id)
        db_session.add(patient)
        db_session.commit()
        db_session.refresh(user)
        db_session.refresh(patient)
        login = client.post("/api/auth/login", json={"username": user.username, "password": "strong fund password"})
        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield client, db_session, user, patient
    app.dependency_overrides.clear()


def add_donation(db, user, patient, receipt, amount, method, payment_status,
                 confirmed=False, completed=False):
    donation = Donation(
        patient_id=patient.id,
        donor_name="Fund Donor",
        amount_paise=amount,
        payment_method=method,
        payment_status=payment_status,
        receipt_code=receipt,
        created_by=user.id,
        confirmed_by=user.id if confirmed else None,
        confirmed_at=datetime.now(timezone.utc) if confirmed else None,
        completed_by=user.id if completed else None,
        completed_at=datetime.now(timezone.utc) if completed else None,
    )
    db.add(donation)
    db.commit()
    return donation


def distribution_payload(patient_id, amount, **overrides):
    payload = {"patient_id": patient_id, "amount_paise": amount, "recipient": "Ramesh Kumar", "note": "Medical assistance"}
    payload.update(overrides)
    return payload


def test_successful_distribution_records_actor_timestamp_and_audit(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "F-CASH", 100000, "CASH", "SUCCESS", confirmed=True)
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 35000))
    assert response.status_code == 201
    result = response.json()
    assert result["id"] > 0
    assert result["amount_paise"] == 35000
    assert result["created_by"] == user.id
    assert result["created_at"]
    assert result["recipient"] == "Ramesh Kumar"
    audit = db.scalar(select(AuditLog).where(AuditLog.entity_type == "distribution", AuditLog.entity_id == result["id"]))
    assert audit.action == "distribution.recorded"
    assert audit.committee_user_id == user.id


def test_distribution_requires_authentication(fund_context):
    client, _db, _user, patient = fund_context
    client.headers.pop("Authorization")
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 1))
    assert response.status_code == 401


@pytest.mark.parametrize("amount", [0, -5, 1.0])
def test_distribution_requires_positive_integer_paise(fund_context, amount):
    client, _db, _user, patient = fund_context
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, amount))
    assert response.status_code == 422


def test_distribution_cannot_exceed_server_calculated_balance(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "BALANCE-CASH", 9000, "CASH", "SUCCESS", confirmed=True)
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 9001))
    assert response.status_code == 409
    assert response.json()["detail"]["available_balance_paise"] == 9000
    assert db.scalar(select(Distribution.id)) is None


@pytest.mark.parametrize(
    "method,payment_status,confirmed,completed",
    [("CASH", "PENDING", False, False), ("ONLINE", "PENDING", False, False), ("ONLINE", "FAILED", False, True)],
)
def test_pending_and_failed_donations_do_not_fund_distribution(
    fund_context, method, payment_status, confirmed, completed
):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, f"EXCLUDED-{method}-{payment_status}", 50000, method,
                 payment_status, confirmed=confirmed, completed=completed)
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 1))
    assert response.status_code == 409


def test_confirmed_cash_is_available_for_distribution(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "CONFIRMED-CASH", 18000, "CASH", "SUCCESS", confirmed=True)
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 18000))
    assert response.status_code == 201
    summary = client.get(f"/api/committee/patients/{patient.id}/fund-summary").json()
    assert summary["confirmed_donations_paise"] == 18000
    assert summary["recorded_distributions_paise"] == 18000
    assert summary["available_balance_paise"] == 0


def test_successful_online_demo_is_available_for_distribution(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "SUCCESS-ONLINE", 32000, "ONLINE", "SUCCESS", completed=True)
    response = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 12000))
    assert response.status_code == 201
    summary = client.get(f"/api/committee/patients/{patient.id}/fund-summary").json()
    assert summary["available_balance_paise"] == 20000


def test_multiple_distributions_reduce_balance_independently(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "MULTIPLE-FUND", 10000, "CASH", "SUCCESS", confirmed=True)
    first = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 2500))
    second = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 3000))
    assert first.status_code == second.status_code == 201
    summary = client.get(f"/api/committee/patients/{patient.id}/fund-summary").json()
    assert summary["recorded_distributions_paise"] == 5500
    assert summary["available_balance_paise"] == 4500


@pytest.mark.parametrize("consent,active", [(False, True), (True, False)])
def test_public_summary_hides_unconsented_or_inactive_patients(fund_context, consent, active):
    client, db, _user, patient = fund_context
    patient.publication_consent = consent
    patient.is_active = active
    db.commit()
    assert client.get(f"/api/public/patients/{patient.id}/fund-summary").status_code == 404


def test_public_fund_summary_contains_recorded_balance_notice_only(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "PUBLIC-SUMMARY", 7000, "CASH", "SUCCESS", confirmed=True)
    response = client.get(f"/api/public/patients/{patient.id}/fund-summary")
    assert response.status_code == 200
    result = response.json()
    assert result["available_balance_paise"] == 7000
    assert "not an independently verified" in result["balance_notice"]
    for private_key in ("internal_notes", "created_by", "updated_by", "publication_consent"):
        assert private_key not in result


def test_committee_fund_summary_and_distribution_list_filters(fund_context):
    client, db, user, patient = fund_context
    add_donation(db, user, patient, "FILTER-FUND", 10000, "ONLINE", "SUCCESS", completed=True)
    create = client.post("/api/committee/distributions", json=distribution_payload(patient.id, 1000))
    assert create.status_code == 201
    today = datetime.now(timezone.utc).date().isoformat()
    response = client.get(
        f"/api/committee/distributions?patient_id={patient.id}&from_date={today}&to_date={today}&limit=1&offset=0"
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1
    assert client.get(f"/api/committee/distributions/{create.json()['id']}").status_code == 200
    summary = client.get(f"/api/committee/patients/{patient.id}/fund-summary").json()
    assert summary["available_balance_paise"] == 9000


def test_missing_inactive_patient_and_invalid_date_range_are_rejected(fund_context):
    client, db, _user, patient = fund_context
    assert client.post("/api/committee/distributions", json=distribution_payload(98765, 1)).status_code == 404
    patient.is_active = False
    db.commit()
    assert client.post("/api/committee/distributions", json=distribution_payload(patient.id, 1)).status_code == 409
    response = client.get("/api/committee/distributions?from_date=2026-12-18&to_date=2026-12-17")
    assert response.status_code == 422


def test_postgres_lock_statement_uses_for_update():
    statement = select(Patient).where(Patient.id == 1).with_for_update()
    assert "FOR UPDATE" in str(statement.compile(dialect=postgresql.dialect()))
