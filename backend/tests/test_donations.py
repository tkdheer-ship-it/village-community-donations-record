import pytest
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.db import get_db
from backend.db import Base
from backend.main import app
from backend.models import AuditLog, CommitteeUser, Donation, Patient
from backend.schemas import CashDonationCreate
from backend.security import hash_password
from backend.services import donations as donation_service


@pytest.fixture
def donation_context(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as client:
        user = CommitteeUser(username="donation-manager", password_hash=hash_password("strong donation password"))
        db_session.add(user)
        db_session.flush()
        patient = Patient(
            display_name="Donation Patient",
            publication_consent=True,
            created_by=user.id,
            internal_notes="private note",
        )
        db_session.add(patient)
        db_session.commit()
        db_session.refresh(user)
        db_session.refresh(patient)
        login = client.post(
            "/api/auth/login", json={"username": user.username, "password": "strong donation password"}
        )
        client.auth_token = login.json()["access_token"]
        client.headers["Authorization"] = f"Bearer {client.auth_token}"
        yield client, db_session, user, patient
    app.dependency_overrides.clear()


def cash_payload(patient_id, **overrides):
    payload = {
        "patient_id": patient_id,
        "donor_name": "  Amit Kumar  ",
        "amount_paise": 125000,
        "payment_method": "CASH",
    }
    payload.update(overrides)
    return payload


def online_payload(patient_id, **overrides):
    payload = {"patient_id": patient_id, "donor_name": "Sunil Kumar", "amount_paise": 25000}
    payload.update(overrides)
    return payload


def create_cash(client, payload, key=None):
    return client.post("/api/committee/donations", json=payload,
                       headers={"Idempotency-Key": key or uuid4().hex})


def create_online(client, payload, key=None):
    return client.post("/api/committee/donations/online-demo", json=payload,
                       headers={"Idempotency-Key": key or uuid4().hex})


def test_cash_donation_starts_pending_and_is_confirmed_once(donation_context):
    client, db, user, patient = donation_context
    created = create_cash(client, cash_payload(patient.id))
    assert created.status_code == 201
    pending = created.json()
    assert pending["payment_status"] == "PENDING"
    assert pending["donor_name"] == "Amit Kumar"
    assert pending["receipt_code"].startswith("VMH-")
    assert pending["created_by"] == user.id
    assert pending["created_at"]
    assert pending["confirmed_at"] is None
    assert "transaction_ref" not in client.get("/api/public/donations").text
    assert client.get("/api/public/donations").json()["total"] == 0

    confirmed = client.post(f"/api/committee/donations/{pending['id']}/confirm-cash")
    assert confirmed.status_code == 200
    assert confirmed.json()["payment_status"] == "SUCCESS"
    assert confirmed.json()["confirmed_by"] == user.id
    assert confirmed.json()["completed_by"] == user.id
    assert confirmed.json()["confirmed_at"]
    assert confirmed.json()["completed_at"]
    assert client.post(f"/api/committee/donations/{pending['id']}/confirm-cash").status_code == 409

    public = client.get("/api/public/donations").json()
    assert public["total"] == 1
    assert public["items"][0]["patient_display_name"] == patient.display_name
    assert public["items"][0]["amount_paise"] == 125000
    assert "transaction_ref" not in str(public)

    audit_actions = set(db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "donation")).all())
    assert {"donation.cash_recorded", "donation.cash_confirmed"}.issubset(audit_actions)


def test_cash_idempotency_replays_same_donation_and_different_keys_allow_repeat(donation_context):
    client, db, _user, patient = donation_context
    payload = cash_payload(patient.id)
    first = create_cash(client, payload, "cash-retry-key")
    replay = create_cash(client, payload, "cash-retry-key")
    assert first.status_code == replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]
    assert db.query(Donation).filter_by(idempotency_key="cash-retry-key").count() == 1
    assert create_cash(client, payload, "cash-new-intent").json()["id"] != first.json()["id"]


def test_idempotency_key_reuse_with_different_request_returns_conflict(donation_context):
    client, _db, _user, patient = donation_context
    assert create_cash(client, cash_payload(patient.id), "reused-key").status_code == 201
    conflict = create_cash(client, cash_payload(patient.id, amount_paise=999), "reused-key")
    assert conflict.status_code == 409
    assert "Check the existing transaction" in conflict.json()["detail"]


def test_online_idempotency_returns_original_pending_simulation(donation_context, monkeypatch):
    client, db, _user, patient = donation_context
    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: True)
    payload = online_payload(patient.id)
    first = create_online(client, payload, "online-retry-key")
    replay = create_online(client, payload, "online-retry-key")
    assert first.status_code == replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]
    assert replay.json()["payment_status"] == "PENDING"
    assert replay.json()["transaction_ref"] == first.json()["transaction_ref"]
    assert db.query(Donation).filter_by(idempotency_key="online-retry-key").count() == 1


def test_idempotency_lookup_is_committee_scoped_and_supports_recovery(donation_context):
    client, _db, _user, patient = donation_context
    donation = create_cash(client, cash_payload(patient.id), "lookup-recovery-key").json()
    response = client.get("/api/committee/donations/by-idempotency-key/lookup-recovery-key")
    assert response.status_code == 200
    assert response.json()["id"] == donation["id"]
    assert "idempotency_key" not in response.json()
    assert client.get("/api/committee/donations/by-idempotency-key/missing-key").status_code == 404


def test_concurrent_cash_requests_with_same_key_create_one_donation(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'concurrent-idempotency.db'}", connect_args={"timeout": 10})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as seed:
        user = CommitteeUser(username="concurrent-manager", password_hash=hash_password("a sufficiently strong password"))
        seed.add(user)
        seed.flush()
        patient = Patient(display_name="Concurrent patient", created_by=user.id)
        seed.add(patient)
        seed.commit()
        user_id, patient_id = user.id, patient.id

    barrier = Barrier(2)
    original_get_patient = donation_service._get_active_patient

    def synchronized_patient(db, patient_id):
        patient = original_get_patient(db, patient_id)
        barrier.wait(timeout=5)
        return patient

    monkeypatch.setattr(donation_service, "_get_active_patient", synchronized_patient)
    payload = CashDonationCreate(patient_id=patient_id, donor_name="Same donor", amount_paise=1000, payment_method="CASH")

    def submit():
        with factory() as db:
            user_row = db.get(CommitteeUser, user_id)
            donation = donation_service.record_cash_donation(db, user_row, payload, "concurrent-cash-key")
            return donation.id

    try:
        with ThreadPoolExecutor(max_workers=2) as workers:
            ids = list(workers.map(lambda _index: submit(), range(2)))
        assert ids[0] == ids[1]
        with factory() as verify:
            assert verify.query(Donation).filter_by(idempotency_key="concurrent-cash-key").count() == 1
            assert verify.query(AuditLog).filter_by(action="donation.cash_recorded").count() == 1
    finally:
        monkeypatch.setattr(donation_service, "_get_active_patient", original_get_patient)
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_cash_creation_requires_committee_authentication(donation_context):
    client, _db, _user, patient = donation_context
    client.headers.pop("Authorization")
    response = create_cash(client, cash_payload(patient.id))
    assert response.status_code == 401


def test_cors_preflight_allows_donation_idempotency_header(donation_context):
    client, _db, _user, _patient = donation_context
    response = client.options(
        "/api/committee/donations",
        headers={
            "Origin": "http://127.0.0.1:5500",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type,idempotency-key",
        },
    )
    assert response.status_code == 200
    assert "idempotency-key" in response.headers["access-control-allow-headers"].lower()


@pytest.mark.parametrize("amount", [0, -1, 1.25, 1.0])
def test_cash_amount_requires_positive_integer_paise(donation_context, amount):
    client, _db, _user, patient = donation_context
    response = create_cash(client, cash_payload(patient.id, amount_paise=amount))
    assert response.status_code == 422


def test_donation_rejects_missing_or_inactive_patient(donation_context):
    client, db, user, patient = donation_context
    assert create_cash(client, cash_payload(99999)).status_code == 404
    patient.is_active = False
    db.commit()
    assert create_cash(client, cash_payload(patient.id)).status_code == 404


def test_online_demo_success_is_server_simulated_and_idempotent(donation_context, monkeypatch):
    client, db, user, patient = donation_context
    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: True)
    started = create_online(client, online_payload(patient.id))
    assert started.status_code == 201
    pending = started.json()
    assert pending["payment_method"] == "ONLINE"
    assert pending["payment_status"] == "PENDING"
    assert pending["transaction_ref"].startswith("DEMO-")
    assert "No real money was transferred" in pending["simulation_notice"]
    assert client.get("/api/public/donations").json()["total"] == 0

    result = client.post(f"/api/committee/donations/online-demo/{pending['id']}/complete")
    assert result.status_code == 200
    assert result.json()["payment_status"] == "SUCCESS"
    assert result.json()["completed_by"] == user.id
    assert result.json()["completed_at"]
    assert client.post(f"/api/committee/donations/online-demo/{pending['id']}/complete").status_code == 409
    assert client.get("/api/public/donations").json()["total"] == 1
    audit = db.scalar(select(AuditLog).where(AuditLog.entity_id == pending["id"], AuditLog.entity_type == "donation"))
    assert audit.action == "donation.online_demo_started"


def test_online_demo_failure_is_not_counted(donation_context, monkeypatch):
    client, _db, _user, patient = donation_context
    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: False)
    started = create_online(client, online_payload(patient.id))
    failed = client.post(f"/api/committee/donations/online-demo/{started.json()['id']}/complete")
    assert failed.status_code == 200
    assert failed.json()["payment_status"] == "FAILED"
    assert client.get("/api/public/donations").json()["total"] == 0
    assert client.get(f"/api/public/patients/{patient.id}").json()["total_donations_paise"] == 0


def test_online_completion_cannot_complete_cash_and_timestamps_are_utc(donation_context):
    client, db, _user, patient = donation_context
    cash = create_cash(client, cash_payload(patient.id)).json()
    response = client.post(f"/api/committee/donations/online-demo/{cash['id']}/complete")
    assert response.status_code == 409
    stored = db.get(Donation, cash["id"])
    assert stored.created_at is not None
    assert Donation.__table__.c.created_at.type.timezone is True


def test_public_patient_donation_history_paginates_and_hides_private_details(donation_context):
    client, db, user, patient = donation_context
    first = create_cash(client, cash_payload(patient.id, amount_paise=1000)).json()
    client.post(f"/api/committee/donations/{first['id']}/confirm-cash")
    second = create_cash(client, cash_payload(patient.id, amount_paise=2000)).json()
    client.post(f"/api/committee/donations/{second['id']}/confirm-cash")
    history = client.get(f"/api/public/patients/{patient.id}/donations?limit=1&offset=0")
    assert history.status_code == 200
    payload = history.json()
    assert payload["total_donations_paise"] == 3000
    assert len(payload["items"]) == 1
    assert "transaction_ref" not in history.text
    assert "private note" not in history.text


def test_public_donations_hide_patients_without_consent(donation_context):
    client, db, user, patient = donation_context
    donation = create_cash(client, cash_payload(patient.id)).json()
    client.post(f"/api/committee/donations/{donation['id']}/confirm-cash")
    patient.publication_consent = False
    db.commit()
    assert client.get("/api/public/donations").json()["total"] == 0
    assert client.get(f"/api/public/patients/{patient.id}/donations").status_code == 404


def test_committee_donation_list_filters_and_keeps_transaction_fields_private_from_public(donation_context):
    client, _db, _user, patient = donation_context
    created = create_cash(client, cash_payload(patient.id)).json()
    response = client.get("/api/committee/donations?payment_method=CASH&payment_status=PENDING")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["transaction_ref"] is None
    assert client.get(f"/api/committee/donations/{created['id']}").status_code == 200


def test_donation_dates_and_status_cannot_be_supplied(donation_context):
    client, _db, _user, patient = donation_context
    response = create_cash(client, cash_payload(patient.id, created_at="2020-01-01T00:00:00Z", payment_status="SUCCESS"))
    assert response.status_code == 422


def test_receipt_and_transaction_references_are_unique(donation_context):
    _client, db, user, patient = donation_context
    first = Donation(
        patient_id=patient.id, donor_name="A", amount_paise=1, payment_method="ONLINE", payment_status="PENDING",
        receipt_code="UNIQUE-R", transaction_ref="UNIQUE-T", created_by=user.id,
    )
    second = Donation(
        patient_id=patient.id, donor_name="B", amount_paise=1, payment_method="ONLINE", payment_status="PENDING",
        receipt_code="UNIQUE-R", transaction_ref="UNIQUE-T", created_by=user.id,
    )
    db.add_all([first, second])
    with pytest.raises(IntegrityError):
        db.commit()


def test_unconfirmed_and_failed_donations_are_not_in_totals(donation_context, monkeypatch):
    client, db, user, patient = donation_context
    pending = create_cash(client, cash_payload(patient.id)).json()
    unconfirmed_success = Donation(
        patient_id=patient.id,
        donor_name="Legacy unconfirmed cash",
        amount_paise=99999,
        payment_method="CASH",
        payment_status="SUCCESS",
        receipt_code="LEGACY-UNCONFIRMED",
        created_by=user.id,
    )
    db.add(unconfirmed_success)
    db.commit()
    monkeypatch.setattr(donation_service, "simulate_demo_payment", lambda: False)
    online = create_online(client, online_payload(patient.id)).json()
    client.post(f"/api/committee/donations/online-demo/{online['id']}/complete")
    total = client.get(f"/api/public/patients/{patient.id}").json()["total_donations_paise"]
    assert total == 0
