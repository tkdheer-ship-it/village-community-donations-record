import bcrypt
import jwt
import pytest
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
from backend.db import get_db
from backend.config import get_settings
from backend.dependencies import require_admin
from backend.main import app
from backend.models import CommitteeUser
from backend.security import hash_password, verify_password


@pytest.fixture
def client(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def add_user(session, username="member", password="correct horse battery staple", role="committee", active=True):
    user = CommitteeUser(
        username=username,
        password_hash=hash_password(password),
        role=role,
        is_active=active,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def test_passwords_are_bcrypt_hashed_and_verified():
    encoded = hash_password("good password")
    assert bcrypt.checkpw(b"good password", encoded.encode("ascii"))
    assert verify_password("good password", encoded)
    assert not verify_password("wrong password", encoded)
    assert not verify_password("x" * 73, encoded)


def test_login_returns_token_and_safe_user_fields(client, db_session):
    add_user(db_session)
    response = client.post("/api/auth/login", json={"username": "member", "password": "correct horse battery staple"})
    assert response.status_code == 200
    result = response.json()
    assert result["token_type"] == "bearer"
    assert result["expires_in"] > 0
    assert result["user"] == {"id": 1, "username": "member", "role": "committee", "is_active": True}
    assert "password_hash" not in response.text


@pytest.mark.parametrize("credentials", [
    {"username": "member", "password": "wrong"},
    {"username": "missing", "password": "wrong"},
])
def test_invalid_login_returns_same_auth_error(client, db_session, credentials):
    add_user(db_session)
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect username or password."


def test_inactive_user_cannot_login(client, db_session):
    add_user(db_session, active=False)
    response = client.post("/api/auth/login", json={"username": "member", "password": "correct horse battery staple"})
    assert response.status_code == 401


def test_deactivated_user_cannot_use_an_existing_token(client, db_session):
    user = add_user(db_session)
    login = client.post("/api/auth/login", json={"username": "member", "password": "correct horse battery staple"})
    token = login.json()["access_token"]
    user.is_active = False
    db_session.commit()

    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_me_requires_valid_token_and_returns_no_hash(client, db_session):
    add_user(db_session)
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    login = client.post("/api/auth/login", json={"username": "member", "password": "correct horse battery staple"})
    response = client.get("/api/auth/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert response.status_code == 200
    assert "password_hash" not in response.text


def test_committee_role_cannot_access_admin_dependency(db_session):
    user = add_user(db_session, role="committee")
    with pytest.raises(HTTPException) as error:
        require_admin(user)
    assert error.value.status_code == 403


def test_admin_role_is_explicit_and_accepted(db_session):
    admin = add_user(db_session, role="admin")
    assert require_admin(admin) is admin


def test_committee_cannot_escalate_by_changing_jwt_role_claim(db_session):
    user = add_user(db_session, role="committee")
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "role": "admin", "type": "access", "iat": now,
         "exp": now + timedelta(minutes=5)},
        get_settings().jwt_secret_key,
        algorithm=get_settings().jwt_algorithm,
    )
    from backend.dependencies import get_current_user

    authenticated = get_current_user(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db_session
    )
    assert authenticated.role == "committee"
    with pytest.raises(HTTPException) as error:
        require_admin(authenticated)
    assert error.value.status_code == 403


def test_token_expiry_is_enforced(db_session):
    user = add_user(db_session)
    expired = jwt.encode(
        {"sub": str(user.id), "role": user.role, "type": "access", "exp": 1},
        get_settings().jwt_secret_key,
        algorithm=get_settings().jwt_algorithm,
    )
    from backend.dependencies import get_current_user

    with pytest.raises(HTTPException) as error:
        get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=expired), db_session)
    assert error.value.status_code == 401
