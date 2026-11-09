from datetime import datetime, timezone

try:
    from fastapi import APIRouter, status
except ImportError:
    class APIRouter:
        def __init__(self, *args, **kwargs): pass
        def get(self, *args, **kwargs): return lambda f: f
        def post(self, *args, **kwargs): return lambda f: f
    class _Status:
        HTTP_200_OK = 200
    status = _Status()

from backend.config import get_settings
from backend.database import check_db_connection
from backend.schemas.health import HealthResponse

router = APIRouter()
settings = get_settings()


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Service Health Check",
    description="Validates overall application health and PostgreSQL database connectivity."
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
