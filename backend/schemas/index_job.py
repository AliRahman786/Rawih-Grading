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


class AdminUploadAcceptedResponse(BaseModel):
    job_id: str
    book_id: str
    status: str = Field(default="queued", description="Initial job state ('queued')")
    is_multi_volume: bool = False
    volume_number: Optional[int] = None
    has_epub: bool = False
    has_pdf: bool = False
    message: str = "Upload accepted and queued for background processing."


class AdminJobStatusResponse(BaseModel):
    job_id: str
    id: str
    book_id: str
    volume_id: Optional[str] = None
    status: str = Field(..., description="'queued', 'pending', 'processing', 'completed', or 'failed'")
    is_multi_volume: bool = False
    volumes_detected: int = 0
    detected_volumes: List[int] = []
    current_volume: Optional[int] = None
    chapters_processed: int = 0
    total_chapters: int = 0
    pages_indexed: int = 0
    entries_indexed: int = 0
    has_epub: bool = False
    has_pdf: bool = False
    pdf_status: Optional[str] = None
    epub_storage_uri: Optional[str] = None
    pdf_storage_uri: Optional[str] = None
    progress_percent: int = 0
    message: str = ""
    error_message: Optional[str] = None
    error_log: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

