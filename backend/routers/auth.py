"""Committee sign-in and authenticated identity endpoints."""

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from backend.dependencies import CurrentUser, DbSession
from backend.limiter import limiter
from backend.models import CommitteeUser
from backend.schemas import CommitteeUserResponse, LoginRequest, TokenResponse
from backend.security import create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
def login(request: Request, payload: LoginRequest, db: DbSession) -> TokenResponse:
    """Authenticate an existing committee account; public signup is not provided."""
    user = db.scalar(select(CommitteeUser).where(CommitteeUser.username == payload.username))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, expires_in = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=CommitteeUserResponse(id=user.id, username=user.username, role=user.role, is_active=user.is_active),
    )


@router.get("/me", response_model=CommitteeUserResponse)
def current_identity(user: CurrentUser) -> CommitteeUserResponse:
    """Return the current user's safe public account fields."""
    return CommitteeUserResponse(id=user.id, username=user.username, role=user.role, is_active=user.is_active)
