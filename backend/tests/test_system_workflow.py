"""Request-level integration test for the complete donation and distribution flow."""

import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.db import get_db
from backend.main import app
from backend.models import AuditLog, CommitteeUser
from backend.security import hash_password
from backend.services import donations as donation_service


@pytest.fixture
def committee_client(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        user = CommitteeUser(
            username="workflow-admin",
            password_hash=hash_password("a sufficiently strong workflow password"),
            role="admin",
        )
        db_session.add(user)
        db_session.commit()
        login = client.post(
            "/api/auth/login",
            json={"username": user.username, "password": "a sufficiently strong workflow password"},
        )
        assert login.status_code == 200
        client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        yield client, db_session, user
    app.dependency_overrides.clear()


def test_patient_to_public_fund_distribution_workflow(committee_client, monkeypatch):
    client, db, user = committee_client
    patient_response = client.post(
        "/api/committee/patients",
        json={
            "display_name": "Workflow Patient",
            "internal_notes": "private workflow note",
            "publication_consent": True,
        },
    )
    assert patient_response.status_code == 201
    patient = patient_response.json()

    cash_response = client.post(
        "/api/committee/donations",
        json={"patient_id": patient["id"], "donor_name": "Cash Donor", "amount_paise": 10000,
              "payment_method": "CASH"},
        headers={"Idempotency-Key": uuid4().hex},
    )
    assert cash_response.status_code == 201
    cash = cash_response.json()
    assert cash["payment_status"] == "PENDING"
    assert client.get("/api/public/donations").json()["total"] == 0

    cash_confirmed = client.post(f"/api/committee/donations/{cash['id']}/confirm-cash")
    assert cash_confirmed.status_code == 200
    assert client.post(f"/api/committee/donations/{cash['id']}/confirm-cash").status_code == 409

    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: True)
    online_success = client.post(
        "/api/committee/donations/online-demo",
        json={"patient_id": patient["id"], "donor_name": "Online Donor", "amount_paise": 5000},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    assert online_success["payment_status"] == "PENDING"
    completed_success = client.post(f"/api/committee/donations/online-demo/{online_success['id']}/complete")
    assert completed_success.status_code == 200
    assert completed_success.json()["payment_status"] == "SUCCESS"
    assert "No real money was transferred" in completed_success.json()["simulation_notice"]
    assert client.post(f"/api/committee/donations/online-demo/{online_success['id']}/complete").status_code == 409

    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: False)
    online_failure = client.post(
        "/api/committee/donations/online-demo",
        json={"patient_id": patient["id"], "donor_name": "Failed Donor", "amount_paise": 9000},
        headers={"Idempotency-Key": uuid4().hex},
    ).json()
    completed_failure = client.post(f"/api/committee/donations/online-demo/{online_failure['id']}/complete")
    assert completed_failure.status_code == 200
    assert completed_failure.json()["payment_status"] == "FAILED"

    public_donations = client.get("/api/public/donations")
    assert public_donations.status_code == 200
    assert public_donations.json()["total"] == 2
    assert sum(row["amount_paise"] for row in public_donations.json()["items"]) == 15000
    assert "transaction_ref" not in public_donations.text
    assert "private workflow note" not in public_donations.text

    public_summary = client.get(f"/api/public/patients/{patient['id']}/fund-summary")
    assert public_summary.status_code == 200
    assert public_summary.json()["confirmed_donations_paise"] == 15000
    assert public_summary.json()["recorded_distributions_paise"] == 0
    assert public_summary.json()["available_balance_paise"] == 15000

    distribution = client.post(
        "/api/committee/distributions",
        json={"patient_id": patient["id"], "amount_paise": 12000, "recipient": "Patient family", "note": None},
    )
    assert distribution.status_code == 201
    after_distribution = client.get(f"/api/committee/patients/{patient['id']}/fund-summary").json()
    assert after_distribution["available_balance_paise"] == 3000

    overdraw = client.post(
        "/api/committee/distributions",
        json={"patient_id": patient["id"], "amount_paise": 3001, "recipient": "Patient family", "note": None},
    )
    assert overdraw.status_code == 409
    assert overdraw.json()["detail"]["available_balance_paise"] == 3000
    assert client.get(f"/api/committee/patients/{patient['id']}/fund-summary").json()["available_balance_paise"] == 3000

    logged_actions = set(
        db.scalars(select(AuditLog.action).where(AuditLog.committee_user_id == user.id)).all()
    )
    assert {
        "patient.registered",
        "donation.cash_recorded",
        "donation.cash_confirmed",
        "donation.online_demo_succeeded",
        "donation.online_demo_failed",
        "distribution.recorded",
    }.issubset(logged_actions)
