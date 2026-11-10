from typing import Any, Dict, List, Optional
from backend.schemas._compat import BaseModel, Field


class ErrorDetail(BaseModel):
    code: str = Field(..., description="Machine-readable error code")
    message: str = Field(..., description="Human-readable error description")
    details: Optional[Any] = Field(None, description="Granular error details or validation violations")


class ErrorResponse(BaseModel):
    """
    Standardized top-level API error envelope.
    """
    error: ErrorDetail
