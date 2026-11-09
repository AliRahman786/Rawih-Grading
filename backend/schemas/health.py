from datetime import datetime
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """
    Standardized health-check response.
    """
    status: str = Field(..., description="Overall service status (healthy/degraded)")
    service: str = Field(..., description="Application name")
    version: str = Field(..., description="Application semantic version")
    environment: str = Field(..., description="Current deployment environment")
    database: str = Field(..., description="PostgreSQL connectivity state (connected/unreachable)")
    timestamp: datetime = Field(..., description="Current UTC timestamp")
