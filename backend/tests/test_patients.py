from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.db import get_db
from backend.main import app
from backend.models import AuditLog, CommitteeUser, Donation, Patient, utc_now
from backend.security import hash_password


@pytest.fixture
def patient_client(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        user = CommitteeUser(username="patient-manager", password_hash=hash_password("strong patient password"))
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        login = test_client.post(
            "/api/auth/login",
            json={"username": user.username, "password": "strong patient password"},
        )
        test_client.auth_token = login.json()["access_token"]
        test_client.headers.update({"Authorization": f"Bearer {test_client.auth_token}"})
        test_client.committee_user_id = user.id
        yield test_client
    app.dependency_overrides.clear()


def make_patient(session, user_id, name, consent=True, active=True, notes="internal context"):
    patient = Patient(
        display_name=name,
        created_by=user_id,
        publication_consent=consent,
        is_active=active,
        internal_notes=notes,
    )
    session.add(patient)
    session.commit()
    session.refresh(patient)
    return patient


def make_donation(session, patient_id, user_id, receipt, status="SUCCESS", amount=12500):
    donation = Donation(
        patient_id=patient_id,
        donor_name="Community Donor",
        amount_paise=amount,
        payment_method="CASH",
        payment_status=status,
        receipt_code=receipt,
        created_by=user_id,
        confirmed_by=user_id if status == "SUCCESS" else None,
        confirmed_at=utc_now() if status == "SUCCESS" else None,
    )
    session.add(donation)
    session.commit()
    return donation


def test_successful_patient_registration_records_consent_actor_and_audit(patient_client, db_session):
    response = patient_client.post(
        "/api/committee/patients",
        json={"display_name": "  Meera Devi  ", "internal_notes": "  Committee note  ", "publication_consent": True},
    )
    assert response.status_code == 201
    patient = response.json()
    assert patient["id"] > 0
    assert patient["display_name"] == "Meera Devi"
    assert patient["internal_notes"] == "Committee note"
    assert patient["publication_consent"] is True
    assert patient["created_by"] == patient_client.committee_user_id
    assert patient["created_at"] and patient["updated_at"]
    audit = db_session.scalar(select(AuditLog).where(AuditLog.entity_id == patient["id"]))
    assert audit.action == "patient.registered"
    assert audit.committee_user_id == patient_client.committee_user_id


def test_patient_registration_requires_authentication(db_session):
    with TestClient(app) as client:
        response = client.post(
            "/api/committee/patients",
            json={"display_name": "A Patient", "publication_consent": False},
        )
    assert response.status_code == 401


@pytest.mark.parametrize("name", ["", "   "])
def test_empty_display_name_is_rejected(patient_client, name):
    response = patient_client.post(
        "/api/committee/patients", json={"display_name": name, "publication_consent": False}
    )
    assert response.status_code == 422


def test_public_listing_returns_only_active_consented_records_and_paginates(patient_client, db_session):
    user_id = patient_client.committee_user_id
    make_patient(db_session, user_id, "Asha Kumari", consent=True)
    make_patient(db_session, user_id, "Asha Private", consent=False)
    make_patient(db_session, user_id, "Asha Inactive", consent=True, active=False)
    make_patient(db_session, user_id, "Ravi Public", consent=True)
    response = patient_client.get("/api/public/patients?search=Asha&limit=1&offset=0")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert len(payload["items"]) == 1
    assert payload["items"][0]["display_name"] == "Asha Kumari"
    assert payload["limit"] == 1 and payload["offset"] == 0


def test_public_response_omits_private_fields_and_counts_success_only(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Public Name")
    make_donation(db_session, patient.id, patient_client.committee_user_id, "PUB-S", amount=24000)
    make_donation(db_session, patient.id, patient_client.committee_user_id, "PUB-P", status="PENDING", amount=88000)
    response = patient_client.get(f"/api/public/patients/{patient.id}")
    assert response.status_code == 200
    result = response.json()
    assert result["total_donations_paise"] == 24000
    assert [row["receipt_code"] for row in result["donations"]] == ["PUB-S"]
    for private_key in ("internal_notes", "created_by", "updated_by", "is_active", "publication_consent"):
        assert private_key not in result
    assert "Committee note" not in response.text


def test_patient_without_consent_is_not_publicly_visible(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Unconsented", consent=False)
    assert patient_client.get(f"/api/public/patients/{patient.id}").status_code == 404


def test_committee_can_view_private_fields(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Private View", consent=False)
    response = patient_client.get(f"/api/committee/patients/{patient.id}")
    assert response.status_code == 200
    assert response.json()["internal_notes"] == "internal context"
    assert response.json()["publication_consent"] is False


def test_patient_update_changes_allowed_fields_and_audits_consent(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Old Name", consent=False)
    prior_updated_at = patient.updated_at
    response = patient_client.patch(
        f"/api/committee/patients/{patient.id}",
        json={"display_name": "  New Name ", "internal_notes": "updated note", "publication_consent": True},
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "New Name"
    assert response.json()["internal_notes"] == "updated note"
    assert response.json()["publication_consent"] is True
    assert response.json()["updated_by"] == patient_client.committee_user_id
    assert datetime.fromisoformat(response.json()["updated_at"]) > prior_updated_at
    actions = set(
        db_session.scalars(select(AuditLog.action).where(AuditLog.entity_id == patient.id)).all()
    )
    assert {"patient.updated", "patient.consent_changed"}.issubset(actions)


def test_patient_update_rejects_unauthorized_and_automatic_fields(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "No Edit")
    patient_client.headers.pop("Authorization")
    assert patient_client.patch(f"/api/committee/patients/{patient.id}", json={"display_name": "Other"}).status_code == 401
    patient_client.headers["Authorization"] = f"Bearer {patient_client.auth_token}"
    assert patient_client.patch(f"/api/committee/patients/{patient.id}", json={"created_by": 999}).status_code == 422


def test_patient_deactivation_hides_record_and_audits_change(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Soon Hidden")
    response = patient_client.patch(
        f"/api/committee/patients/{patient.id}/status", json={"is_active": False}
    )
    assert response.status_code == 200 and response.json()["is_active"] is False
    assert patient_client.get(f"/api/public/patients/{patient.id}").status_code == 404
    action = db_session.scalar(select(AuditLog.action).where(AuditLog.entity_id == patient.id).order_by(AuditLog.id.desc()))
    assert action == "patient.deactivated"


def test_deactivation_preserves_donation_history(patient_client, db_session):
    patient = make_patient(db_session, patient_client.committee_user_id, "Has Record")
    donation = make_donation(db_session, patient.id, patient_client.committee_user_id, "KEEP-ME")
    patient_client.patch(f"/api/committee/patients/{patient.id}/status", json={"is_active": False})
    assert db_session.scalar(select(func.count(Donation.id)).where(Donation.id == donation.id)) == 1
    assert patient_client.get(f"/api/committee/patients/{patient.id}").status_code == 200


def test_committee_search_and_pagination(patient_client, db_session):
    user_id = patient_client.committee_user_id
    make_patient(db_session, user_id, "Search One", consent=False)
    make_patient(db_session, user_id, "Search Two", consent=False)
    make_patient(db_session, user_id, "Other Name", consent=False)
    response = patient_client.get("/api/committee/patients?search=Search&limit=1&offset=1")
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1
    assert "internal_notes" in response.json()["items"][0]


def test_patient_ids_and_update_payload_are_validated(patient_client):
    assert patient_client.get("/api/public/patients/0").status_code == 422
    assert patient_client.patch("/api/committee/patients/1", json={}).status_code == 422
    assert patient_client.patch("/api/committee/patients/1", json={"created_at": "2020-01-01"}).status_code == 422
