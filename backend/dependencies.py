"""Reusable authentication and authorization dependencies."""

from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.db import get_db
from backend.models import CommitteeUser

bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> CommitteeUser:
    """Decode a bearer JWT and load its active committee account."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    token = credentials.credentials
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        subject = payload.get("sub")
        if payload.get("type") != "access" or not isinstance(subject, str):
            raise unauthorized
        user_id = int(subject)
    except (jwt.PyJWTError, ValueError, TypeError):
        raise unauthorized
    user = db.scalar(select(CommitteeUser).where(CommitteeUser.id == user_id))
    if user is None or not user.is_active or user.role not in {"admin", "committee"}:
        raise unauthorized
    return user


require_authenticated_user = get_current_user
CurrentUser = Annotated[CommitteeUser, Depends(require_authenticated_user)]


def require_admin(user: CurrentUser) -> CommitteeUser:
    """Restrict a route to an explicitly assigned administrator role."""
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required.")
    return user
