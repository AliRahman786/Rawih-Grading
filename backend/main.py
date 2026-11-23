import logging
import os
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.v1.endpoints import admin_web
from backend.api.v1.router import api_v1_router
from backend.config import get_settings
from backend.database import SessionLocal, check_db_connection, close_db_pool, ensure_neon_search_schema
from backend.logging_config import setup_logging
from backend.schemas.error import ErrorDetail, ErrorResponse
from backend.schemas.health import HealthResponse

# Initialize structured logging
settings = get_settings()
setup_logging(log_level=settings.LOG_LEVEL, log_format=settings.LOG_FORMAT)
logger = logging.getLogger("rawihgrading.main")


def _bootstrap_admin_user() -> None:
    """
    Idempotently creates or updates the initial Administrator user in PostgreSQL
    when BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD are configured.
    """
    email = (os.getenv("BOOTSTRAP_ADMIN_EMAIL") or os.getenv("INITIAL_ADMIN_EMAIL") or "").strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or os.getenv("INITIAL_ADMIN_PASSWORD") or ""
    if not email or not password or SessionLocal is None:
        return None

    full_name = (os.getenv("BOOTSTRAP_ADMIN_NAME") or "Rawih Administrator").strip()
    db = SessionLocal()
    try:
        from backend.api.v1.endpoints.auth import _hash_pw
        from backend.models.user import User

        pw_hash = _hash_pw(password)
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            existing.hashed_password = pw_hash
            existing.role = "admin"
            existing.is_active = True
            existing.is_verified = True
            if full_name and not existing.full_name:
                existing.full_name = full_name
            db.commit()
            logger.info(f"Bootstrapped/updated administrator account for '{email}'")
        else:
            admin_user = User(
                id=str(uuid.uuid4()),
                email=email,
                hashed_password=pw_hash,
                full_name=full_name,
                role="admin",
                is_active=True,
                is_verified=True,
            )
            db.add(admin_user)
            db.commit()
            logger.info(f"Created initial administrator account for '{email}'")
    except Exception as exc:
        db.rollback()
        logger.warning(f"Administrator bootstrap failed: {exc}")
    finally:
        db.close()
    return None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan lifecycle manager.
    Validates startup integrity and performs graceful shutdown.
    """
    logger.info(
        f"Starting {settings.PROJECT_NAME} (v{settings.VERSION}) "
        f"in [{settings.ENVIRONMENT}] mode"
    )
    is_db_ready = check_db_connection()
    if is_db_ready:
        logger.info("PostgreSQL database connection verified successfully")
        ensure_neon_search_schema()
        _bootstrap_admin_user()
        try:
            from backend.workers.tasks import recover_incomplete_jobs
            recovered = recover_incomplete_jobs()
            if recovered:
                logger.info(f"Recovered {len(recovered)} interrupted PDF indexing job(s) on startup: {recovered}")
        except Exception as rec_exc:
            logger.warning(f"Startup background job recovery check skipped: {rec_exc}")
    else:
        logger.warning("PostgreSQL database is currently unreachable; health will report degraded")

    yield

    logger.info(f"Shutting down {settings.PROJECT_NAME} gracefully")
    close_db_pool()


import fastapi.routing as _fastapi_routing


class RawihFastAPI(FastAPI):
    @property
    def routes(self):
        if hasattr(_fastapi_routing, "iter_route_contexts"):
            return list(_fastapi_routing.iter_route_contexts(self.router.routes))
        return self.router.routes


# Configure FastAPI application instance
app = RawihFastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    openapi_url=f"{settings.API_V1_PREFIX}/openapi.json" if settings.ENVIRONMENT != "production" else None,
    lifespan=lifespan
)

# ---------------------------------------------------------------------------
# CORS Security Configuration
# ---------------------------------------------------------------------------
_allowed_origins = settings.ALLOWED_ORIGINS if isinstance(settings.ALLOWED_ORIGINS, list) else [str(settings.ALLOWED_ORIGINS)]
_has_wildcard_origin = "*" in _allowed_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=not _has_wildcard_origin,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    expose_headers=["Content-Length", "X-Request-ID"]
)


# ---------------------------------------------------------------------------
# Global Exception Handlers (Standardized Error Envelope)
# ---------------------------------------------------------------------------
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """
    Handles standard HTTP exceptions with structured error envelopes.
    """
    logger.warning(
        f"HTTPException [{exc.status_code}] on {request.method} {request.url.path}: {exc.detail}"
    )
    error_response = ErrorResponse(
        error=ErrorDetail(
            code=f"HTTP_{exc.status_code}",
            message=str(exc.detail)
        )
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=error_response.model_dump()
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Handles Pydantic request validation errors gracefully.
    """
    logger.info(
        f"Validation error on {request.method} {request.url.path}: {exc.errors()}"
    )
    error_response = ErrorResponse(
        error=ErrorDetail(
            code="VALIDATION_ERROR",
            message="Invalid request body or parameters.",
            details=exc.errors()
        )
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=error_response.model_dump()
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catches unhandled errors, logs complete stack trace with a correlation error_id,
    and returns structured safe diagnostics instead of an opaque silent failure.
    """
    error_id = uuid.uuid4().hex[:10]
    logger.error(
        f"Unhandled server error [{error_id}] on {request.method} {request.url.path}: {exc}",
        exc_info=True
    )
    error_response = ErrorResponse(
        error=ErrorDetail(
            code="INTERNAL_SERVER_ERROR",
            message=f"An unexpected server error occurred ({type(exc).__name__}, ref: {error_id}).",
            details={
                "error_id": error_id,
                "error_type": type(exc).__name__,
                "path": request.url.path,
            },
        )
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response.model_dump()
    )


# ---------------------------------------------------------------------------
# Root Metadata, Health Endpoint, Web Admin Portal, & API Version Routing
# ---------------------------------------------------------------------------
@app.get(
    "/",
    tags=["Health"],
    summary="Service Root Status",
    include_in_schema=True,
)
def root_service_info():
    return {
        "service": "RawihGrading API",
        "status": "running",
        "health": "/health",
        "admin": "/admin",
    }


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Health"],
    summary="Root Health Check",
    include_in_schema=True
)
def root_health_check() -> HealthResponse:
    """Convenience top-level health probe for container/orchestrator health checks."""
    from backend.api.v1.endpoints.health import get_health
    return get_health()


# Mount self-contained Admin Web Portal at /admin
app.include_router(admin_web.router)

# Register API v1 Versioned Router
app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
