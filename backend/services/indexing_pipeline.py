import logging
import re
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Tuple
try:
    from sqlalchemy import func
    from sqlalchemy.orm import Session
except ImportError:
    func = None
    Session = None

try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.index_job import IndexJob
except ImportError:
    Book = None
    BookPage = None
    BookVolume = None
    IndexJob = None

from backend.services.pdf_validator import PdfValidationService
from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.indexing_pipeline")


def normalize_arabic_search_text(raw_arabic: str) -> str:
    """
    Normalizes classical Arabic text into a searchable representation using ArabicTextNormalizer.
    """
    return ArabicTextNormalizer.normalize_arabic(raw_arabic)


class BookIndexingPipeline:
    """
    Complete Arabic Book Indexing Pipeline:
    - Receives accepted/partially accepted PDFs.
    - Extracts Arabic text page by page preserving boundaries.
    - Generates normalized searchable text for full-text lookup without OCR.
    - Enforces idempotency: Prevents duplicate indexing of already indexed volumes.
    - Supports job retry on failure.
    - Records comprehensive extraction logs and progress tracking.
    """

    @classmethod
    def index_book_volume(
        cls,
        db: Session,
        book_id: str,
        volume_id: str,
        pdf_bytes: bytes,
        user_id: Optional[str] = None,
        force_reindex: bool = False
    ) -> IndexJob:
        """
        Executes the indexing pipeline for an accepted PDF volume.
        """
        # 1. Fetch volume and book records
        volume = db.query(BookVolume).filter(BookVolume.id == volume_id).first()
        if not volume:
            raise ValueError(f"BookVolume '{volume_id}' not found.")

        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            raise ValueError(f"Book '{book_id}' not found.")

        # 2. Check for duplicate processing (Rule: Do not reprocess an already indexed PDF)
        existing_job = db.query(IndexJob).filter(
            IndexJob.volume_id == volume_id,
            IndexJob.status == "completed"
        ).first()

        existing_pages_count = db.query(BookPage).filter(BookPage.volume_id == volume_id).count()

        if existing_job and existing_pages_count > 0 and not force_reindex:
            logger.info(f"Volume {volume_id} has already been indexed with {existing_pages_count} pages. Skipping duplicate indexing.")
            return existing_job

        # 3. Create or reuse existing IndexJob (for retry)
        active_job = db.query(IndexJob).filter(
            IndexJob.volume_id == volume_id
        ).order_by(IndexJob.created_at.desc()).first()

        if not active_job or (active_job.status == "completed" and force_reindex):
            active_job = IndexJob(
                id=str(uuid.uuid4()),
                book_id=book_id,
                volume_id=volume_id,
                initiated_by_user_id=user_id,
                status="processing",
                retry_count=0,
                processing_log=f"[{datetime.utcnow().isoformat()}] Indexing pipeline started.\n"
            )
            db.add(active_job)
            db.commit()
            db.refresh(active_job)
        else:
            # Retry existing failed job
            active_job.status = "processing"
            active_job.retry_count += 1
            active_job.processing_log = (
                (active_job.processing_log or "") +
                f"\n[{datetime.utcnow().isoformat()}] Retrying job (Attempt {active_job.retry_count + 1}).\n"
            )
            active_job.error_log = None
            db.commit()

        # 4. If reindexing or retrying, purge any partial pages previously inserted
        if existing_pages_count > 0:
            db.query(BookPage).filter(BookPage.volume_id == volume_id).delete(synchronize_session=False)
            db.commit()

        # 5. Execute extraction & validation via PyMuPDF
        try:
            report, extracted_pages = PdfValidationService.validate_and_extract(
                pdf_bytes, filename=f"vol_{volume.volume_number}.pdf"
            )

            if report.status == "REJECTED":
                active_job.status = "failed"
                rejection_msg = "; ".join(report.rejection_reasons)
                active_job.error_log = f"Rejected by validator: {rejection_msg}"
                active_job.processing_log += f"[{datetime.utcnow().isoformat()}] FAILED: {rejection_msg}\n"
                db.commit()
                return active_job

            active_job.total_pages_detected = report.total_pages
            active_job.overall_quality_score = int(report.overall_quality_score * 100)
            active_job.processing_log += (
                f"[{datetime.utcnow().isoformat()}] Detected {report.total_pages} pages. "
                f"Validation status: {report.status}. Arabic ratio: {report.overall_arabic_ratio * 100:.1f}%\n"
            )

            # 6. Process and persist each page
            pages_saved = 0
            for page_tuple in extracted_pages:
                pdf_pg, printed_pg, page_text, char_cnt, is_usable = page_tuple

                # Generate normalized searchable text
                searchable = normalize_arabic_search_text(page_text)

                # Page-level quality score
                page_quality = 100 if is_usable else 0
                if char_cnt > 0 and is_usable:
                    # Ratio of Arabic characters
                    ar_chars = sum(1 for c in page_text if '\u0600' <= c <= '\u06FF')
                    ratio = ar_chars / char_cnt if char_cnt > 0 else 0
                    page_quality = int(ratio * 100)

                page = BookPage(
                    id=str(uuid.uuid4()),
                    book_id=book_id,
                    volume_id=volume_id,
                    pdf_page_number=pdf_pg,
                    printed_page_number=printed_pg,
                    page_text_arabic=page_text,
                    searchable_text=searchable,
                    character_count=char_cnt,
                    quality_score=page_quality,
                    is_text_layer_valid=is_usable
                )
                db.add(page)
                pages_saved += 1

            # 7. Update volume metadata
            volume.total_pages = pages_saved
            volume.pdf_sha256 = report.sha256_hash
            volume.file_size_bytes = report.file_size_bytes

            # 8. Mark job completed
            active_job.pages_processed = pages_saved
            active_job.status = "completed"
            active_job.processing_log += (
                f"[{datetime.utcnow().isoformat()}] Successfully indexed {pages_saved} pages into book_pages table.\n"
            )

            # Mark book verified if volume index is accepted
            if report.status == "ACCEPTED":
                book.is_verified = True

            db.commit()
            db.refresh(active_job)
            return active_job

        except Exception as e:
            logger.error(f"Error executing indexing pipeline: {str(e)}", exc_info=True)
            db.rollback()
            active_job.status = "failed"
            active_job.error_log = str(e)
            active_job.processing_log = (active_job.processing_log or "") + f"[{datetime.utcnow().isoformat()}] FATAL: {str(e)}\n"
            db.commit()
            return active_job

    @classmethod
    def retry_failed_job(
        cls,
        db: Session,
        job_id: str,
        pdf_bytes: bytes,
        user_id: Optional[str] = None
    ) -> IndexJob:
        """
        Retries a previously failed indexing job.
        """
        job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
        if not job:
            raise ValueError(f"IndexJob '{job_id}' not found.")

        if not job.volume_id:
            raise ValueError(f"IndexJob '{job_id}' has no associated volume_id.")

        return cls.index_book_volume(
            db=db,
            book_id=job.book_id,
            volume_id=job.volume_id,
            pdf_bytes=pdf_bytes,
            user_id=user_id,
            force_reindex=True
        )

    @classmethod
    def get_dashboard_summary(cls, db: Session) -> Dict:
        """
        Computes real-time statistics for the administrator indexing dashboard.
        """
        total = db.query(func.count(IndexJob.id)).scalar() or 0
        pending = db.query(func.count(IndexJob.id)).filter(IndexJob.status == "pending").scalar() or 0
        processing = db.query(func.count(IndexJob.id)).filter(IndexJob.status == "processing").scalar() or 0
        completed = db.query(func.count(IndexJob.id)).filter(IndexJob.status == "completed").scalar() or 0
        failed = db.query(func.count(IndexJob.id)).filter(IndexJob.status == "failed").scalar() or 0

        total_pages = db.query(func.count(BookPage.id)).scalar() or 0
        avg_quality = db.query(func.avg(IndexJob.overall_quality_score)).filter(IndexJob.status == "completed").scalar() or 0.0

        recent_jobs = db.query(IndexJob).order_by(IndexJob.created_at.desc()).limit(20).all()

        return {
            "stats": {
                "total_jobs": total,
                "pending_jobs": pending,
                "processing_jobs": processing,
                "completed_jobs": completed,
                "failed_jobs": failed,
                "total_pages_indexed": total_pages,
                "average_quality_score": round(float(avg_quality), 2),
            },
            "recent_jobs": recent_jobs
        }
