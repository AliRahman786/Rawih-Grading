"""
Persistent background PDF OCR and indexing worker implementation for RawihGrading.
Supports:
- Durable job creation with unique job IDs, status tracking, and retry limits.
- Reading staged PDFs from Google Cloud Storage or local persistent storage so jobs survive backend restarts.
- Automatic retry and failure recovery for interrupted ('pending' / 'processing') or retryable ('failed') jobs.
"""
import base64
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

try:
    from sqlalchemy.orm import Session
    from backend.database import SessionLocal
    from backend.models.book import Book, BookVolume
    from backend.models.index_job import IndexJob
except ImportError:
    Session = Any  # type: ignore
    SessionLocal = None
    Book = BookVolume = IndexJob = None  # type: ignore

from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.storage_service import StorageService

logger = logging.getLogger("rawihgrading.workers")


def execute_pdf_indexing_job(
    job_id: str,
    db: Optional[Session] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_bytes_b64: Optional[str] = None,
    enable_ocr: bool = True,
    retain_unreadable_pages_for_review: bool = True,
    max_retries: int = 3,
) -> Optional[IndexJob]:
    """
    Executes a persistent PDF OCR and indexing job by ID.
    If pdf_bytes is not supplied in memory (e.g., after a backend restart or separate worker process),
    reads the durable PDF stream from StorageService using the BookVolume record in PostgreSQL.
    Automatically retries transient failures up to max_retries.
    """
    owns_session = False
    if db is None:
        if SessionLocal is None:
            raise RuntimeError("Database SessionLocal is not configured.")
        db = SessionLocal()
        owns_session = True

    try:
        job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
        if not job:
            raise ValueError(f"IndexJob '{job_id}' not found.")

        volume = db.query(BookVolume).filter(BookVolume.id == job.volume_id).first() if job.volume_id else None
        if not volume:
            volume = db.query(BookVolume).filter(BookVolume.book_id == job.book_id).first()
        if not volume:
            job.status = "failed"
            job.error_log = f"Associated BookVolume for job '{job_id}' not found."
            db.commit()
            return job

        resolved_bytes = pdf_bytes
        if resolved_bytes is None and pdf_bytes_b64:
            resolved_bytes = base64.b64decode(pdf_bytes_b64.encode("ascii"))

        if resolved_bytes is None:
            resolved_bytes = StorageService.read_pdf_bytes(
                book_id=job.book_id,
                volume_number=volume.volume_number,
                db=db,
                volume=volume,
            )

        effective_max_retries = getattr(job, "max_retries", None) or max_retries
        attempt = 0

        while attempt <= effective_max_retries:
            attempt += 1
            now_utc = datetime.now(timezone.utc)
            job.status = "processing"
            if getattr(job, "started_at", None) is None:
                job.started_at = now_utc
            volume.processing_status = "PROCESSING"
            db.commit()

            try:
                updated_job = BookIndexingPipeline.index_book_volume(
                    db=db,
                    book_id=job.book_id,
                    volume_id=volume.id,
                    pdf_bytes=resolved_bytes,
                    user_id=job.initiated_by_user_id,
                    force_reindex=True,
                    enable_ocr=enable_ocr,
                    retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
                    existing_job_id=job.id,
                )
                if updated_job.status == "completed":
                    updated_job.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    return updated_job
                # Validation rejection is deterministic; do not retry a corrupt/rejected file
                if updated_job.error_log and "Rejected by validator" in updated_job.error_log:
                    updated_job.completed_at = datetime.now(timezone.utc)
                    volume.processing_status = "FAILED"
                    db.commit()
                    return updated_job
                if attempt > effective_max_retries:
                    updated_job.status = "failed"
                    updated_job.completed_at = datetime.now(timezone.utc)
                    volume.processing_status = "FAILED"
                    db.commit()
                    return updated_job
            except Exception as exc:
                logger.warning(
                    "Job %s attempt %d/%d failed: %s",
                    job_id,
                    attempt,
                    effective_max_retries,
                    exc,
                )
                db.rollback()
                job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
                volume = db.query(BookVolume).filter(BookVolume.id == volume.id).first()
                if job is None:
                    return None
                job.retry_count = int(getattr(job, "retry_count", 0) or 0) + 1
                job.error_log = str(exc)
                now_iso = datetime.now(timezone.utc).isoformat()
                job.processing_log = (
                    (getattr(job, "processing_log", "") or "")
                    + f"\n[{now_iso}] Worker attempt {attempt} failed: {exc}"
                )
                if attempt > effective_max_retries:
                    job.status = "failed"
                    job.completed_at = datetime.now(timezone.utc)
                    if volume is not None:
                        volume.processing_status = "FAILED"
                    db.commit()
                    return job
                db.commit()

        return job
    finally:
        if owns_session:
            db.close()


def recover_incomplete_jobs(
    db: Optional[Session] = None,
    enable_ocr: bool = True,
    retain_unreadable_pages_for_review: bool = True,
) -> List[str]:
    """
    Finds any IndexJob records left in 'pending' or 'processing' state (e.g., interrupted by a
    backend container restart) or 'failed' jobs with remaining retries, and resumes their execution
    using the durable PDF stored in StorageService.
    Returns the list of recovered job IDs.
    """
    owns_session = False
    if db is None:
        if SessionLocal is None:
            return []
        db = SessionLocal()
        owns_session = True

    recovered_ids: List[str] = []
    try:
        candidates = (
            db.query(IndexJob)
            .filter(IndexJob.status.in_(["pending", "processing"]))
            .order_by(IndexJob.created_at.asc())
            .all()
        )
        for job in candidates:
            raw_log = (getattr(job, "processing_log", None) or "").strip()
            if '"job_type": "unified_admin_upload"' in raw_log or '"job_type":"unified_admin_upload"' in raw_log:
                # Streaming EPUB uploads stage temporary files in ephemeral /tmp/;
                # if interrupted by a container restart, mark cleanly as failed rather than trying PDF OCR.
                job.status = "failed"
                job.error_log = "Background EPUB indexing was interrupted by a server restart. Please re-upload."
                job.completed_at = datetime.now(timezone.utc)
                db.commit()
                continue
            try:
                res = execute_pdf_indexing_job(
                    job_id=job.id,
                    db=db,
                    enable_ocr=enable_ocr,
                    retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
                )
                if res is not None:
                    recovered_ids.append(job.id)
            except Exception as exc:
                logger.error("Failed to recover incomplete job %s: %s", job.id, exc)
                job.status = "failed"
                job.error_log = f"Startup recovery failed: {exc}"
                db.commit()
        return recovered_ids
    finally:
        if owns_session:
            db.close()


from backend.workers.streaming_epub_worker import process_admin_upload_job  # noqa: E402, F401


def process_uploaded_pdf_stub(
    book_id: str,
    file_path: str = "",
    db: Optional[Session] = None,
    job_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Backward-compatible entry point that delegates to the persistent PDF indexing worker.
    """
    if job_id and db is not None:
        job = execute_pdf_indexing_job(job_id=job_id, db=db)
        if job is not None:
            return {
                "status": job.status,
                "job_id": job.id,
                "book_id": job.book_id,
                "volume_id": job.volume_id,
                "pages_processed": job.pages_processed,
                "ocr_pages_processed": getattr(job, "ocr_pages_processed", 0),
                "pages_needing_manual_review": getattr(job, "pages_needing_manual_review", 0),
                "retry_count": job.retry_count,
                "message": "Persistent PDF OCR and indexing worker completed.",
            }
    return {
        "status": "pending",
        "book_id": book_id,
        "file_path": file_path,
        "message": "PDF ingestion worker ready",
    }
