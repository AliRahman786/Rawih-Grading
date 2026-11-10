from datetime import datetime
from typing import Any, List, Optional
from backend.schemas._compat import BaseModel, Field


class IndexJobBase(BaseModel):
    book_id: str
    volume_id: Optional[str] = None
    status: str = Field(default="pending", description="'pending', 'processing', 'completed', 'failed'")
    retry_count: int = 0
    max_retries: int = 3
    total_pages_detected: int = 0
    pages_processed: int = 0
    ocr_pages_processed: int = 0
    pages_needing_manual_review: int = 0
    statements_extracted: int = 0
    overall_quality_score: int = 0
    error_log: Optional[str] = None
    processing_log: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class IndexJobRead(IndexJobBase):
    id: str
    initiated_by_user_id: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class IndexJobDashboardStats(BaseModel):
    total_jobs: int = 0
    pending_jobs: int = 0
    processing_jobs: int = 0
    completed_jobs: int = 0
    failed_jobs: int = 0
    total_pages_indexed: int = 0
    average_quality_score: float = 0.0


class IndexDashboardResponse(BaseModel):
    stats: IndexJobDashboardStats
    recent_jobs: List[IndexJobRead] = []

    def __init__(self, **data: Any):
        if "recent_jobs" in data and data["recent_jobs"] is not None:
            data["recent_jobs"] = [
                j if isinstance(j, (dict, IndexJobRead)) else IndexJobRead.model_validate(j)
                for j in data["recent_jobs"]
            ]
        super().__init__(**data)

