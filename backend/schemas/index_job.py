from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self):
            return self.__dict__
    def Field(default=None, **kwargs):
        return default
    def ConfigDict(**kwargs):
        return {}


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
    model_config = ConfigDict(from_attributes=True)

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
