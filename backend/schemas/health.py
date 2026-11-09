from datetime import datetime

try:
    from pydantic import BaseModel, Field
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self, **kwargs):
            return self.__dict__

    def Field(default=None, **kwargs):
        return default


class HealthResponse(BaseModel):
    """
    Standardized health-check response.
    """
    status: str = Field(..., description="Overall service status (healthy/degraded/ready)")
    service: str = Field(..., description="Application name")
    version: str = Field(..., description="Application semantic version")
    environment: str = Field(..., description="Current deployment environment")
    database: str = Field(..., description="PostgreSQL connectivity state (connected/unreachable)")
    timestamp: datetime = Field(..., description="Current UTC timestamp")
