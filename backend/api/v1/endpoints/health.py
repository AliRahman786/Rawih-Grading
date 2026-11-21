from datetime import datetime, timezone
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status

from backend.api.v1.endpoints.auth import require_admin
from backend.config import get_settings
from backend.database import check_db_connection
from backend.schemas.health import HealthResponse
from backend.schemas.user import UserProfileResponse

router = APIRouter()
settings = get_settings()


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Service Health Check",
    description="Validates overall application liveness and PostgreSQL database connectivity."
)
def get_health() -> HealthResponse:
    """
    Returns the real-time operational status of the API and its primary database.
    """
    is_db_connected = check_db_connection()

    return HealthResponse(
        status="healthy" if is_db_connected else "degraded",
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        database="connected" if is_db_connected else "unreachable",
        timestamp=datetime.now(timezone.utc)
    )


@router.get(
    "/ready",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Cloud Run Readiness Probe",
    description="Verifies that the service and database connection pool are ready to serve traffic."
)
def get_readiness() -> HealthResponse:
    """
    Readiness endpoint for Google Cloud Run and Kubernetes probes.
    In production environment, returns HTTP 503 if PostgreSQL is unreachable.
    """
    is_db_connected = check_db_connection()
    if settings.ENVIRONMENT == "production" and not is_db_connected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unreachable; instance not ready for production traffic."
        )

    return HealthResponse(
        status="ready" if is_db_connected else "degraded_ready",
        service=settings.PROJECT_NAME,
        version=settings.VERSION,
        environment=settings.ENVIRONMENT,
        database="connected" if is_db_connected else "unreachable",
        timestamp=datetime.now(timezone.utc)
    )


@router.get(
    "/health/storage",
    status_code=status.HTTP_200_OK,
    summary="Verify Active Storage Backend Health (Admin Only)",
    description="Executes an authenticated operational health check against Google Drive, GCS, or local storage."
)
def get_storage_health(
    perform_roundtrip: bool = False,
    current_admin: UserProfileResponse = Depends(require_admin),
):
    from backend.services.storage_service import StorageService
    return StorageService.verify_operational_status(perform_roundtrip=perform_roundtrip)

