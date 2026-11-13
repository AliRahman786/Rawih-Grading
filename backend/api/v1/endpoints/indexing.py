from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Query, status
try:
    from fastapi import BackgroundTasks, File, Form, UploadFile
except ImportError:
    BackgroundTasks = object
    File = Form = lambda *a, **kw: None
    UploadFile = object

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.index_job import IndexJob
except ImportError:
    Session = None
    get_db = lambda: None
    IndexJob = None

from backend.api.v1.endpoints.admin_upload import read_upload_file_chunked, upload_and_index_pdf
from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.index_job import IndexDashboardResponse, IndexJobRead
from backend.schemas.pdf_upload import PdfUploadResponse
from backend.schemas.user import UserProfileResponse
from backend.services.indexing_pipeline import BookIndexingPipeline

router = APIRouter()


@router.post(
    "/upload",
    response_model=PdfUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload & Index Arabic Book PDF (Canonical Indexing Alias)",
    description="Canonical alias to /api/v1/admin/pdf/upload so clients calling either endpoint use the identical multipart contract."
)
async def upload_pdf_via_indexing_endpoint(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Arabic reference book PDF file"),
    book_id: Optional[str] = Form(None),
    title_arabic: Optional[str] = Form(None),
    book_title_arabic: Optional[str] = Form(None),
    title_english: Optional[str] = Form(None),
    book_title_english: Optional[str] = Form(None),
    author_arabic: str = Form(...),
    author_english: str = Form(...),
    volume_number: int = Form(1, ge=1),
    number_of_volumes: int = Form(1, ge=1),
    total_volumes: Optional[int] = Form(None, ge=1),
    author_death_year_hijri: Optional[int] = Form(None),
    publisher: Optional[str] = Form(None),
    edition: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    enable_ocr: bool = Form(True),
    retain_unreadable_pages_for_review: bool = Form(False),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return await upload_and_index_pdf(
        file=file,
        book_id=book_id,
        title_arabic=title_arabic,
        book_title_arabic=book_title_arabic,
        title_english=title_english,
        book_title_english=book_title_english,
        author_arabic=author_arabic,
        author_english=author_english,
        volume_number=volume_number,
        number_of_volumes=number_of_volumes,
        total_volumes=total_volumes,
        author_death_year_hijri=author_death_year_hijri,
        publisher=publisher,
        edition=edition,
        description=description,
        enable_ocr=enable_ocr,
        retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
        background_tasks=background_tasks,
        current_admin=current_admin,
        db=db,
    )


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
    summary="Retry Failed or Pending Indexing Job",
    description="Retries a failed or incomplete indexing job using its persisted PDF in storage or an optional replacement PDF."
)
async def retry_indexing_job(
    job_id: str,
    file: Optional[UploadFile] = File(None, description="Optional replacement volume PDF file"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Retries an indexing job that encountered an error or needs re-extraction.
    If no file is uploaded, reads the durable PDF from StorageService.
    """
    from backend.workers.tasks import execute_pdf_indexing_job

    job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IndexJob '{job_id}' not found."
        )

    pdf_bytes = None
    if file is not None and getattr(file, "filename", None):
        pdf_bytes = await read_upload_file_chunked(file)

    try:
        updated_job = execute_pdf_indexing_job(
            job_id=job_id,
            db=db,
            pdf_bytes=pdf_bytes,
            enable_ocr=True,
            retain_unreadable_pages_for_review=True,
        )
        return updated_job
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to retry indexing job: {str(e)}"
        )


@router.post(
    "/jobs/recover",
    response_model=List[str],
    summary="Recover Interrupted Indexing Jobs",
    description="Resumes any 'pending' or 'processing' indexing jobs interrupted by a backend restart."
)
def recover_interrupted_indexing_jobs(
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    from backend.workers.tasks import recover_incomplete_jobs
    return recover_incomplete_jobs(db=db, enable_ocr=True, retain_unreadable_pages_for_review=True)

