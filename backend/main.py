"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.config import get_settings
from backend.limiter import limiter
from backend.routers.auth import router as auth_router
from backend.routers.donations import committee_router as committee_donations_router
from backend.routers.donations import public_patient_router as patient_donations_router
from backend.routers.donations import public_router as public_donations_router
from backend.routers.distributions import committee_patient_router as committee_fund_summary_router
from backend.routers.distributions import committee_router as committee_distributions_router
from backend.routers.distributions import public_patient_router as public_fund_summary_router
from backend.routers.patients import committee_router as committee_patients_router
from backend.routers.patients import public_router as public_patients_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Community medical donation management API.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(public_patients_router, prefix=settings.api_prefix)
app.include_router(committee_patients_router, prefix=settings.api_prefix)
app.include_router(public_donations_router, prefix=settings.api_prefix)
app.include_router(patient_donations_router, prefix=settings.api_prefix)
app.include_router(committee_donations_router, prefix=settings.api_prefix)
app.include_router(public_fund_summary_router, prefix=settings.api_prefix)
app.include_router(committee_fund_summary_router, prefix=settings.api_prefix)
app.include_router(committee_distributions_router, prefix=settings.api_prefix)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Report that the API process is responsive."""
    return {"status": "ok"}
