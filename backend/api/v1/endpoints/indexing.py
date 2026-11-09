from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Query, status
try:
    from fastapi import File, UploadFile
except ImportError:
    File = lambda *a, **kw: None
    UploadFile = object

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.index_job import IndexJob
except ImportError:
    Session = None
    get_db = lambda: None
    IndexJob = None

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.index_job import IndexDashboardResponse, IndexJobRead
from backend.schemas.user import UserProfileResponse
from backend.services.indexing_pipeline import BookIndexingPipeline

router = APIRouter()


@router.get(
    "/dashboard",
    response_model=IndexDashboardResponse,
    summary="Administrator Indexing Dashboard",
    description="Provides real-time statistics on book indexing pipelines, active jobs, page counts, and recent logs."
)
def get_indexing_dashboard(
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Returns summary statistics: total jobs, pending, processing, completed, failed, total pages, and recent audit logs.
    """
    return BookIndexingPipeline.get_dashboard_summary(db)


@router.get(
    "/jobs",
    response_model=List[IndexJobRead],
    summary="List Indexing Jobs",
    description="Lists all background indexing jobs with optional status filtering."
)
def list_indexing_jobs(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by 'pending', 'processing', 'completed', 'failed'"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(IndexJob)
    if status_filter:
        query = query.filter(IndexJob.status == status_filter)
    return query.order_by(IndexJob.created_at.desc()).offset(skip).limit(limit).all()


@router.get(
    "/jobs/{job_id}",
    response_model=IndexJobRead,
    summary="Get Job Details & Logs",
    description="Retrieves a specific indexing job including full processing audit logs and errors."
)
def get_indexing_job_details(
    job_id: str,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IndexJob with ID '{job_id}' not found."
        )
    return job


@router.post(
    "/jobs/{job_id}/retry",
    response_model=IndexJobRead,
    summary="Retry Failed Indexing Job",
    description="Allows administrator to re-run a failed or incomplete indexing job by re-providing the volume PDF."
)
async def retry_indexing_job(
    job_id: str,
    file: UploadFile = File(..., description="Original volume PDF file"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Retries an indexing job that encountered an error or needs re-extraction.
    """
    job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IndexJob '{job_id}' not found."
        )

    pdf_bytes = await file.read()
    try:
        updated_job = BookIndexingPipeline.retry_failed_job(
            db=db,
            job_id=job_id,
            pdf_bytes=pdf_bytes
        )
        return updated_job
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to retry indexing job: {str(e)}"
        )
