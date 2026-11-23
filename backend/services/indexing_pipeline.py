import logging
import re
import uuid
from datetime import datetime, timezone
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
    from backend.models.narrator import Narrator
    from backend.models.statement import Citation, ScholarlyStatement
except ImportError:
    class _DummyCol:
        def __init__(self, name: str):
            self.name = name

        def __eq__(self, other):
            return (self.name, "==", other)

        def desc(self):
            return self

    class _DummyMeta(type):
        def __getattr__(cls, name):
            return _DummyCol(name)

    class _BaseDummyEntity(metaclass=_DummyMeta):
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

    class Book(_BaseDummyEntity): pass
    class BookVolume(_BaseDummyEntity): pass
    class BookPage(_BaseDummyEntity): pass
    class IndexJob(_BaseDummyEntity): pass
    class Narrator(_BaseDummyEntity): pass
    class ScholarlyStatement(_BaseDummyEntity): pass
    class Citation(_BaseDummyEntity): pass

from backend.schemas.book import BookCreate
from backend.schemas.epub import EpubUploadResponse
from backend.schemas.pdf_upload import PdfUploadResponse, PdfValidationReport
from backend.services.arabic_normalizer import ArabicTextNormalizer
from backend.services.citation_verifier import CitationVerificationService
from backend.services.epub_service import EpubService
from backend.services.pdf_validator import PdfValidationService
from backend.services.statement_extractor import ScholarlyStatementExtractionService
from backend.services.storage_service import StorageService

logger = logging.getLogger("rawihgrading.indexing_pipeline")


def normalize_arabic_search_text(raw_arabic: Optional[str]) -> str:
    """
    Normalizes classical Arabic text into a searchable representation using ArabicTextNormalizer.
    """
    if not raw_arabic or not raw_arabic.strip():
        return ""
    return ArabicTextNormalizer.normalize_arabic(raw_arabic)


def _slugify(title: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s-]", "", title.lower()).strip()
    slug = re.sub(r"[\s-]+", "-", cleaned)
    return slug or f"book-{uuid.uuid4().hex[:8]}"


class BookIndexingPipeline:
    """
    Complete Arabic Book Indexing Pipeline:
    - Receives accepted/partially accepted/scanned PDFs (with pluggable Arabic OCR via ArabicOcrService).
    - Extracts Arabic text page by page preserving boundaries and printed vs physical PDF page numbers.
    - Stores original vocalized Arabic (`page_text_arabic`) separately from normalized (`searchable_text`).
    - Identifies narrators (`Narrator`), extracts scholarly grading statements (`ScholarlyStatementExtractionService`),
      and executes 7-point citation verification (`CitationVerificationService`).
    - Enforces idempotency, transaction rollback on failure, and background job staging/retry.
    """

    @classmethod
    def _match_narrator_on_page(
        cls,
        db: Session,
        page_text_arabic: str,
        searchable_text: str
    ) -> Optional[object]:
        try:
            narrators = db.query(Narrator).all()
        except Exception:
            return None

        if not narrators:
            return None

        for narrator in narrators:
            canon_ar = getattr(narrator, "canonical_name_arabic", None) or ""
            norm_ar = getattr(narrator, "normalized_search_name", None) or ArabicTextNormalizer.normalize_arabic(canon_ar)
            if canon_ar and canon_ar in page_text_arabic:
                return narrator
            if norm_ar and len(norm_ar) >= 5 and norm_ar in searchable_text:
                return narrator
        return None

    @classmethod
    def _extract_and_verify_page_statements(
        cls,
        db: Session,
        book: object,
        volume: object,
        page: object,
        logs: List[str]
    ) -> Tuple[int, int]:
        if ScholarlyStatement is None or Citation is None:
            return 0, 0

        narrator = cls._match_narrator_on_page(
            db=db,
            page_text_arabic=page.page_text_arabic or "",
            searchable_text=page.searchable_text or "",
        )
        if narrator is None:
            return 0, 0

        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(
            page_text=page.page_text_arabic or "",
            book_author_arabic=getattr(book, "author_arabic", None) or "المؤلف",
            book_author_english=getattr(book, "author_english", None) or "Author",
        )
        if not drafts:
            return 0, 0

        statements_count = 0
        verified_count = 0

        for draft in drafts:
            stmt = ScholarlyStatement(
                id=str(uuid.uuid4()),
                narrator_id=narrator.id,
                scholar_name_arabic=draft.scholar_name_arabic,
                scholar_name_english=draft.scholar_name_english,
                scholar_death_year_hijri=draft.scholar_death_year_hijri,
                verdict_type=draft.verdict_type,
                grade_term_arabic=draft.grade_term_arabic,
                grade_term_english=draft.grade_term_english,
                attribution_type=draft.attribution_type,
                extraction_confidence=int(round(draft.confidence * 100)),
                verification_status="pending_review",
                statement_arabic=draft.statement_arabic,
            )
            db.add(stmt)
            db.flush()

            cit = Citation(
                id=str(uuid.uuid4()),
                statement_id=stmt.id,
                book_id=book.id,
                volume_id=volume.id,
                page_id=page.id,
                volume_number=volume.volume_number,
                printed_page_number=page.printed_page_number,
                pdf_page_number=page.pdf_page_number,
                arabic_passage=draft.original_passage,
                start_char_offset=draft.start_char,
                end_char_offset=draft.end_char,
                verification_status="UNVERIFIED",
            )
            db.add(cit)
            db.flush()

            try:
                ver_report = CitationVerificationService.verify_citation(
                    db=db,
                    citation_id=cit.id,
                    update_database=False,
                )
                cit.verification_status = ver_report.status
                cit.verification_failure_reasons = (
                    "; ".join(ver_report.failure_reasons) if ver_report.failure_reasons else None
                )
                cit.pdf_page_url = ver_report.pdf_page_url
                if ver_report.is_technically_verified:
                    verified_count += 1
            except Exception as ver_exc:
                cit.verification_status = "UNVERIFIED"
                cit.verification_failure_reasons = f"Verification exception: {ver_exc}"

            statements_count += 1

        if statements_count > 0:
            logs.append(
                f"Page {page.pdf_page_number}: Extracted {statements_count} scholarly statement(s) "
                f"for narrator '{narrator.canonical_name_arabic}' ({verified_count} citation(s) VERIFIED)."
            )
        return statements_count, verified_count

    @classmethod
    def index_book_volume(
        cls,
        db: Session,
        book_id: str,
        volume_id: str,
        pdf_bytes: bytes,
        user_id: Optional[str] = None,
        force_reindex: bool = False,
        enable_ocr: bool = True,
        retain_unreadable_pages_for_review: bool = False,
        existing_job_id: Optional[str] = None,
    ) -> IndexJob:
        """
        Executes the indexing pipeline for an existing Book and BookVolume record.
        """
        volume = db.query(BookVolume).filter(BookVolume.id == volume_id).first()
        if not volume:
            raise ValueError(f"BookVolume '{volume_id}' not found.")

        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            raise ValueError(f"Book '{book_id}' not found.")

        existing_job = db.query(IndexJob).filter(
            IndexJob.volume_id == volume_id,
            IndexJob.status == "completed"
        ).first()

        existing_pages_q = db.query(BookPage).filter(BookPage.volume_id == volume_id)
        existing_pages_count = (
            existing_pages_q.count()
            if hasattr(existing_pages_q, "count")
            else len(existing_pages_q.all())
        )

        if existing_job and existing_pages_count > 0 and not force_reindex:
            return existing_job

        if existing_job_id:
            active_job = db.query(IndexJob).filter(IndexJob.id == existing_job_id).first()
        else:
            active_job = db.query(IndexJob).filter(
                IndexJob.volume_id == volume_id
            ).order_by(IndexJob.created_at.desc()).first()

        now_utc = datetime.now(timezone.utc)
        now_iso = now_utc.isoformat()
        if not active_job or (getattr(active_job, "status", "") == "completed" and force_reindex and not existing_job_id):
            active_job = IndexJob(
                id=str(uuid.uuid4()),
                book_id=book_id,
                volume_id=volume_id,
                initiated_by_user_id=user_id,
                status="processing",
                retry_count=0,
                max_retries=3,
                ocr_pages_processed=0,
                pages_needing_manual_review=0,
                statements_extracted=0,
                started_at=now_utc,
                processing_log=f"[{now_iso}] Indexing pipeline started.\n"
            )
            db.add(active_job)
            db.commit()
            db.refresh(active_job)
        else:
            prev_status = getattr(active_job, "status", "")
            active_job.status = "processing"
            if getattr(active_job, "started_at", None) is None:
                active_job.started_at = now_utc
            if prev_status == "failed" or (prev_status != "pending" and not existing_job_id):
                active_job.retry_count = int(getattr(active_job, "retry_count", 0) or 0) + 1
                active_job.processing_log = (
                    (getattr(active_job, "processing_log", "") or "") +
                    f"\n[{now_iso}] Retrying job (Attempt {active_job.retry_count + 1}).\n"
                )
            else:
                active_job.processing_log = (
                    (getattr(active_job, "processing_log", "") or "") +
                    f"\n[{now_iso}] Executing staged background job.\n"
                )
            active_job.error_log = None
            db.commit()

        if existing_pages_count > 0:
            try:
                db.query(BookPage).filter(BookPage.volume_id == volume_id).delete(synchronize_session=False)
            except TypeError:
                db.query(BookPage).filter(BookPage.volume_id == volume_id).delete()
            db.commit()

        try:
            report, detailed_pages = PdfValidationService.validate_and_extract_detailed(
                pdf_bytes,
                filename=f"vol_{volume.volume_number}.pdf",
                enable_ocr=enable_ocr,
                retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
            )

            if report.status == "REJECTED":
                active_job.status = "failed"
                active_job.completed_at = datetime.now(timezone.utc)
                rejection_msg = "; ".join(report.rejection_reasons)
                active_job.error_log = f"Rejected by validator: {rejection_msg}"
                active_job.processing_log = (active_job.processing_log or "") + f"[{now_iso}] FAILED: {rejection_msg}\n"
                volume.processing_status = "FAILED"
                db.commit()
                return active_job

            active_job.total_pages_detected = report.total_pages
            active_job.ocr_pages_processed = report.pages_ocr_extracted
            active_job.pages_needing_manual_review = report.pages_needing_manual_review
            active_job.overall_quality_score = int(report.overall_quality_score * 100)
            active_job.processing_log = (active_job.processing_log or "") + (
                f"[{now_iso}] Detected {report.total_pages} pages. "
                f"Validation status: {report.status}. OCR pages: {report.pages_ocr_extracted}. "
                f"Manual review pages: {report.pages_needing_manual_review}. "
                f"Arabic ratio: {report.overall_arabic_ratio * 100:.1f}%\n"
            )

            pages_saved = 0
            total_statements = 0
            stmt_logs: List[str] = []

            for pdf_pg, printed_pg, page_text, extr_method, ocr_conf, needs_review in detailed_pages:
                searchable = normalize_arabic_search_text(page_text)
                char_cnt = len(page_text)
                is_usable = extr_method != "MANUAL_REVIEW_REQUIRED"
                page_quality = int(round(ocr_conf * 100)) if is_usable else 0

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
                    is_text_layer_valid=is_usable,
                    extraction_method=extr_method,
                    ocr_confidence=int(round(ocr_conf * 100)),
                    needs_manual_review=bool(needs_review),
                )
                db.add(page)
                db.flush()
                pages_saved += 1

                if is_usable:
                    stmt_cnt, _ = cls._extract_and_verify_page_statements(
                        db=db,
                        book=book,
                        volume=volume,
                        page=page,
                        logs=stmt_logs,
                    )
                    total_statements += stmt_cnt

            volume.total_pages = pages_saved
            volume.pdf_sha256 = report.sha256_hash
            volume.file_size_bytes = report.file_size_bytes
            volume.processing_status = "NEEDS_MANUAL_REVIEW" if report.status == "NEEDS_MANUAL_REVIEW" else "READY"

            active_job.pages_processed = pages_saved
            active_job.statements_extracted = total_statements
            active_job.status = "completed"
            active_job.completed_at = datetime.now(timezone.utc)
            if stmt_logs:
                active_job.processing_log += "\n".join(stmt_logs) + "\n"
            active_job.processing_log += (
                f"[{now_iso}] Successfully indexed {pages_saved} pages into book_pages table.\n"
            )

            if report.status in ("ACCEPTED", "PARTIALLY_ACCEPTED"):
                book.is_verified = True

            db.commit()
            db.refresh(active_job)
            return active_job

        except Exception as e:
            logger.error(f"Error executing indexing pipeline: {str(e)}", exc_info=True)
            db.rollback()
            active_job.status = "failed"
            active_job.completed_at = datetime.now(timezone.utc)
            active_job.error_log = str(e)
            active_job.processing_log = (active_job.processing_log or "") + f"[{now_iso}] FATAL: {str(e)}\n"
            db.commit()
            return active_job

    @classmethod
    def run_indexing_pipeline(
        cls,
        db: Session,
        book_in: BookCreate,
        volume_number: int,
        pdf_bytes: bytes,
        filename: str,
        initiated_by_user_id: Optional[str] = None,
        explicit_book_id: Optional[str] = None,
        enable_ocr: bool = True,
        retain_unreadable_pages_for_review: bool = False,
        auto_extract_statements: bool = True,
    ) -> PdfUploadResponse:
        """
        End-to-end validation, Google Cloud Storage persistence, and PostgreSQL page/statement/citation indexing.
        """
        logs: List[str] = []
        now_utc = datetime.now(timezone.utc)
        now_str = now_utc.isoformat()
        logs.append(f"[{now_str}] Starting indexing pipeline for '{filename}' (Vol {volume_number}).")

        report, detailed_pages = PdfValidationService.validate_and_extract_detailed(
            file_bytes=pdf_bytes,
            filename=filename,
            enable_ocr=enable_ocr,
            retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
        )

        slug = book_in.slug or _slugify(book_in.title_english)
        book = None
        if explicit_book_id and explicit_book_id.strip():
            book = db.query(Book).filter(Book.id == explicit_book_id.strip()).first()
        if not book:
            book = db.query(Book).filter(Book.slug == slug).first()

        if not book:
            assigned_book_id = (
                explicit_book_id.strip()
                if (explicit_book_id and explicit_book_id.strip())
                else str(uuid.uuid4())
            )
            book = Book(
                id=assigned_book_id,
                slug=slug,
                title_arabic=book_in.title_arabic,
                title_english=book_in.title_english,
                author_arabic=book_in.author_arabic,
                author_english=book_in.author_english,
                author_death_year_hijri=book_in.author_death_year_hijri,
                edition=book_in.edition,
                publisher=book_in.publisher,
                editor=book_in.editor,
                publication_year=book_in.publication_year,
                copyright_info=book_in.copyright_info,
                total_volumes=max(book_in.total_volumes, volume_number),
                is_verified=(report.status in ("ACCEPTED", "PARTIALLY_ACCEPTED")),
                description=book_in.description,
            )
            db.add(book)
            db.flush()
        else:
            if volume_number > getattr(book, "total_volumes", 1):
                book.total_volumes = volume_number
            if report.status in ("ACCEPTED", "PARTIALLY_ACCEPTED"):
                book.is_verified = True

        volume = (
            db.query(BookVolume)
            .filter(BookVolume.book_id == book.id, BookVolume.volume_number == volume_number)
            .first()
        )
        if not volume or getattr(volume, "volume_number", None) != volume_number:
            volume = BookVolume(
                id=str(uuid.uuid4()),
                book_id=book.id,
                volume_number=volume_number,
                volume_title=f"الجزء {volume_number}",
                total_pages=report.total_pages,
                pdf_storage_path=f"gs://rawih-books/{book.slug}/vol_{volume_number}.pdf",
                file_size_bytes=report.file_size_bytes,
                pdf_sha256=report.sha256_hash,
                processing_status="PROCESSING",
            )
            db.add(volume)
            db.flush()
        else:
            volume.total_pages = report.total_pages
            volume.file_size_bytes = report.file_size_bytes
            volume.pdf_sha256 = report.sha256_hash
            volume.processing_status = "PROCESSING"

        job = IndexJob(
            id=str(uuid.uuid4()),
            book_id=book.id,
            volume_id=volume.id,
            initiated_by_user_id=initiated_by_user_id,
            status="processing",
            retry_count=0,
            max_retries=3,
            total_pages_detected=report.total_pages,
            pages_processed=0,
            ocr_pages_processed=report.pages_ocr_extracted,
            pages_needing_manual_review=report.pages_needing_manual_review,
            statements_extracted=0,
            overall_quality_score=int(report.overall_quality_score * 100),
            started_at=now_utc,
        )
        db.add(job)
        db.flush()

        if report.status == "REJECTED":
            err_msg = "; ".join(report.rejection_reasons)
            volume.processing_status = "FAILED"
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            job.error_log = err_msg
            job.processing_log = "\n".join(logs + [f"[ERROR] {err_msg}"])
            db.commit()
            raise ValueError(f"PDF rejected by validation pipeline: {err_msg}")

        final_vol_status = "NEEDS_MANUAL_REVIEW" if report.status == "NEEDS_MANUAL_REVIEW" else "READY"
        uploaded_gcs = False
        try:
            storage_meta = StorageService.upload_pdf_volume(
                book_id=book.id,
                volume_number=volume_number,
                pdf_bytes=pdf_bytes,
                original_filename=filename,
                processing_status=final_vol_status,
                db=db,
                volume=volume,
            )
            StorageService.persist_metadata_to_volume(volume, storage_meta)
            uploaded_gcs = True
            if not StorageService.verify_stored_object(
                book_id=book.id,
                volume_number=volume_number,
                expected_sha256=report.sha256_hash,
                db=db,
                volume=volume,
            ):
                raise RuntimeError("Uploaded PDF object failed post-upload existence or SHA-256 verification.")
        except Exception as storage_exc:
            volume.processing_status = "FAILED"
            job.status = "failed"
            job.completed_at = datetime.now(timezone.utc)
            job.error_log = f"Storage upload failed: {storage_exc}"
            db.commit()
            raise RuntimeError(f"Failed to store PDF in cloud storage: {storage_exc}") from storage_exc

        try:
            db.query(BookPage).filter(BookPage.volume_id == volume.id).delete()

            pages_saved = 0
            total_statements = 0
            total_verified_citations = 0

            for pdf_pg_num, printed_pg_num, clean_text, extr_method, ocr_conf, needs_review in detailed_pages:
                norm_text = normalize_arabic_search_text(clean_text)
                page_record = BookPage(
                    id=str(uuid.uuid4()),
                    book_id=book.id,
                    volume_id=volume.id,
                    pdf_page_number=pdf_pg_num,
                    printed_page_number=printed_pg_num,
                    page_text_arabic=clean_text,
                    searchable_text=norm_text,
                    character_count=len(clean_text),
                    quality_score=int(round(ocr_conf * 100)),
                    is_text_layer_valid=(extr_method != "MANUAL_REVIEW_REQUIRED"),
                    extraction_method=extr_method,
                    ocr_confidence=int(round(ocr_conf * 100)),
                    needs_manual_review=bool(needs_review),
                )
                db.add(page_record)
                db.flush()
                pages_saved += 1

                if auto_extract_statements and extr_method != "MANUAL_REVIEW_REQUIRED":
                    stmt_cnt, ver_cnt = cls._extract_and_verify_page_statements(
                        db=db,
                        book=book,
                        volume=volume,
                        page=page_record,
                        logs=logs,
                    )
                    total_statements += stmt_cnt
                    total_verified_citations += ver_cnt

            volume.processing_status = final_vol_status
            job.status = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.pages_processed = pages_saved
            job.ocr_pages_processed = report.pages_ocr_extracted
            job.pages_needing_manual_review = report.pages_needing_manual_review
            job.statements_extracted = total_statements
            job.processing_log = "\n".join(logs)

            db.commit()
            db.refresh(book)
            db.refresh(volume)
        except Exception as db_exc:
            db.rollback()
            if uploaded_gcs:
                try:
                    StorageService.delete_pdf_volume(book.id, volume_number, db=db, volume=volume)
                except Exception:
                    pass
            raise RuntimeError(f"Database indexing transaction failed and rolled back cleanly: {db_exc}") from db_exc

        return PdfUploadResponse(
            book_id=book.id,
            volume_id=volume.id,
            job_id=job.id,
            job_status=job.status,
            book_title_arabic=book.title_arabic,
            title_arabic=book.title_arabic,
            title_english=book.title_english,
            volume_number=volume.volume_number,
            status=report.status,
            processing_status=volume.processing_status,
            total_pages_inspected=report.total_pages,
            valid_arabic_pages_indexed=pages_saved,
            scanned_or_empty_pages_rejected=report.pages_empty,
            ocr_pages_processed=report.pages_ocr_extracted,
            pages_needing_manual_review=report.pages_needing_manual_review,
            sha256_hash=report.sha256_hash,
            storage_uri=volume.pdf_storage_path,
            gcs_bucket_name=volume.gcs_bucket_name,
            gcs_object_name=volume.gcs_object_name,
            book=book,
            volume=volume,
            validation_report=report,
            pages_saved=pages_saved,
            statements_extracted=total_statements,
            citations_verified=total_verified_citations,
            message=(
                f"PDF validated ({report.status}). Stored at {volume.pdf_storage_path} and "
                f"indexed {pages_saved} of {report.total_pages} pages into PostgreSQL (job_id={job.id})."
            ),
        )

    @classmethod
    def stage_upload_for_background_indexing(
        cls,
        db: Session,
        book_in: BookCreate,
        volume_number: int,
        pdf_bytes: bytes,
        filename: str,
        initiated_by_user_id: Optional[str] = None,
        explicit_book_id: Optional[str] = None,
    ) -> Tuple[PdfUploadResponse, str]:
        """
        Stages a PDF upload in Google Cloud Storage (or local persistent volume) and creates a
        persistent pending IndexJob in PostgreSQL so expensive OCR and indexing run in a background
        worker without blocking HTTP requests and survive backend restarts.
        """
        if not filename.lower().endswith(".pdf") or not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF upload: file must have a .pdf extension and valid %PDF- header.")

        sha256_hash = PdfValidationService.compute_sha256(pdf_bytes)
        file_size = len(pdf_bytes)
        slug = book_in.slug or _slugify(book_in.title_english)

        book = None
        if explicit_book_id and explicit_book_id.strip():
            book = db.query(Book).filter(Book.id == explicit_book_id.strip()).first()
        if not book:
            book = db.query(Book).filter(Book.slug == slug).first()

        if not book:
            assigned_book_id = (
                explicit_book_id.strip()
                if (explicit_book_id and explicit_book_id.strip())
                else str(uuid.uuid4())
            )
            book = Book(
                id=assigned_book_id,
                slug=slug,
                title_arabic=book_in.title_arabic,
                title_english=book_in.title_english,
                author_arabic=book_in.author_arabic,
                author_english=book_in.author_english,
                author_death_year_hijri=book_in.author_death_year_hijri,
                edition=book_in.edition,
                publisher=book_in.publisher,
                editor=book_in.editor,
                publication_year=book_in.publication_year,
                copyright_info=book_in.copyright_info,
                total_volumes=max(book_in.total_volumes, volume_number),
                is_verified=False,
                description=book_in.description,
            )
            db.add(book)
            db.flush()

        volume = (
            db.query(BookVolume)
            .filter(BookVolume.book_id == book.id, BookVolume.volume_number == volume_number)
            .first()
        )
        if not volume or getattr(volume, "volume_number", None) != volume_number:
            volume = BookVolume(
                id=str(uuid.uuid4()),
                book_id=book.id,
                volume_number=volume_number,
                volume_title=f"الجزء {volume_number}",
                total_pages=0,
                file_size_bytes=file_size,
                pdf_sha256=sha256_hash,
                processing_status="PROCESSING",
            )
            db.add(volume)
            db.flush()
        else:
            volume.file_size_bytes = file_size
            volume.pdf_sha256 = sha256_hash
            volume.processing_status = "PROCESSING"

        storage_meta = StorageService.upload_pdf_volume(
            book_id=book.id,
            volume_number=volume_number,
            pdf_bytes=pdf_bytes,
            original_filename=filename,
            processing_status="PROCESSING",
        )
        StorageService.persist_metadata_to_volume(volume, storage_meta)

        job = IndexJob(
            id=str(uuid.uuid4()),
            book_id=book.id,
            volume_id=volume.id,
            initiated_by_user_id=initiated_by_user_id,
            status="pending",
            retry_count=0,
            max_retries=3,
            total_pages_detected=0,
            pages_processed=0,
            ocr_pages_processed=0,
            pages_needing_manual_review=0,
            statements_extracted=0,
            overall_quality_score=0,
            processing_log=f"Staged PDF '{filename}' at {storage_meta.storage_uri}; queued for background OCR & indexing.",
        )
        db.add(job)
        db.commit()
        db.refresh(book)
        db.refresh(volume)

        staged_report = PdfValidationReport(
            status="PENDING_BACKGROUND_INDEXING",
            filename=filename,
            file_size_bytes=file_size,
            sha256_hash=sha256_hash,
            total_pages=0,
            pages_with_usable_text=0,
            pages_empty=0,
            overall_arabic_ratio=0.0,
            overall_quality_score=0.0,
            warnings=["Queued for asynchronous OCR and page indexing."],
            page_details=[],
        )

        resp = PdfUploadResponse(
            book_id=book.id,
            volume_id=volume.id,
            job_id=job.id,
            job_status=job.status,
            book_title_arabic=book.title_arabic,
            title_arabic=book.title_arabic,
            title_english=book.title_english,
            volume_number=volume.volume_number,
            status="ACCEPTED",
            processing_status="PROCESSING",
            total_pages_inspected=0,
            valid_arabic_pages_indexed=0,
            scanned_or_empty_pages_rejected=0,
            sha256_hash=sha256_hash,
            storage_uri=volume.pdf_storage_path,
            gcs_bucket_name=volume.gcs_bucket_name,
            gcs_object_name=volume.gcs_object_name,
            book=book,
            volume=volume,
            validation_report=staged_report,
            pages_saved=0,
            message=f"PDF uploaded to {volume.pdf_storage_path} and queued for background indexing (job_id={job.id}).",
        )
        return resp, job.id

    @classmethod
    def retry_failed_job(
        cls,
        db: Session,
        job_id: str,
        pdf_bytes: Optional[bytes] = None,
        user_id: Optional[str] = None,
        enable_ocr: bool = True,
        retain_unreadable_pages_for_review: bool = True,
    ) -> IndexJob:
        """
        Retries a previously failed or staged indexing job.
        If pdf_bytes is None, loads the persisted PDF bytes from StorageService using BookVolume metadata.
        """
        job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
        if not job:
            raise ValueError(f"IndexJob '{job_id}' not found.")

        if not job.volume_id:
            raise ValueError(f"IndexJob '{job_id}' has no associated volume_id.")

        volume = db.query(BookVolume).filter(BookVolume.id == job.volume_id).first()
        resolved_bytes = pdf_bytes
        if resolved_bytes is None:
            vol_num = getattr(volume, "volume_number", 1) if volume else 1
            resolved_bytes = StorageService.read_pdf_bytes(
                book_id=job.book_id,
                volume_number=vol_num,
                db=db,
                volume=volume,
            )

        return cls.index_book_volume(
            db=db,
            book_id=job.book_id,
            volume_id=job.volume_id,
            pdf_bytes=resolved_bytes,
            user_id=user_id,
            force_reindex=True,
            enable_ocr=enable_ocr,
            retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
            existing_job_id=job.id,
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

    @classmethod
    def index_epub_volume(
        cls,
        db: Session,
        epub_bytes: bytes,
        title_arabic: str,
        title_english: str,
        author_arabic: str,
        author_english: str,
        volume_number: int = 1,
        book_id: Optional[str] = None,
        author_death_year_hijri: Optional[int] = None,
        user_id: Optional[str] = None,
        filename: Optional[str] = None,
    ) -> EpubUploadResponse:
        """
        EPUB – Search Engine Only:
        - Uploads original EPUB file to Google Cloud Storage under `search-data/` prefix and verifies existence.
        - Stores EPUB metadata separately in PostgreSQL (`volume.epub_*` columns), never overwriting PDF metadata.
        - Extracts Arabic text, chapter headings, and original printed page numbers.
        - Indexes into BookPage with extraction_method='EPUB' and chapter_title preserved.
        - Identifies narrators and scholarly statements for narrator search and AI analysis.
        - Never fabricates text or page numbers.
        """
        report = EpubService.validate_and_extract_epub(
            epub_bytes=epub_bytes,
            manual_title=title_arabic,
            manual_author=author_arabic,
        )

        if report.status == "REJECTED":
            reasons = "; ".join(report.rejection_reasons)
            raise ValueError(f"EPUB validation rejected: {reasons}")

        # Resolve or create canonical Book
        resolved_book_id = book_id or _slugify(title_english)
        book = db.query(Book).filter(Book.id == resolved_book_id).first()
        if not book:
            book = db.query(Book).filter(Book.slug == _slugify(title_english)).first()

        if not book:
            book = Book(
                id=resolved_book_id,
                slug=_slugify(title_english),
                title_arabic=title_arabic.strip(),
                title_english=title_english.strip(),
                author_arabic=author_arabic.strip(),
                author_english=author_english.strip(),
                author_death_year_hijri=author_death_year_hijri,
                total_volumes=max(1, volume_number),
                is_verified=True,
            )
            db.add(book)
            db.flush()
        else:
            if volume_number > int(getattr(book, "total_volumes", 1) or 1):
                book.total_volumes = volume_number
            book.is_verified = True
            db.flush()

        # Resolve or create canonical BookVolume without touching PDF storage fields
        volume = db.query(BookVolume).filter(
            BookVolume.book_id == book.id,
            BookVolume.volume_number == volume_number,
        ).first()

        has_existing_pdf = bool(
            volume and (getattr(volume, "pdf_storage_path", None) or getattr(volume, "gcs_object_name", None))
        )

        if not volume:
            volume = BookVolume(
                id=str(uuid.uuid4()),
                book_id=book.id,
                volume_number=volume_number,
                volume_title=f"Volume {volume_number}",
                total_pages=len(report.pages),
                epub_total_pages=len(report.pages),
                epub_chapters_count=len(report.chapters_detected),
                epub_processing_status="INDEXED",
                processing_status="INDEXED",
            )
            db.add(volume)
            db.flush()
        else:
            volume.epub_total_pages = len(report.pages)
            volume.epub_chapters_count = len(report.chapters_detected)
            volume.epub_processing_status = "INDEXED"
            if not has_existing_pdf:
                volume.total_pages = len(report.pages)
                volume.processing_status = "INDEXED"
            db.flush()

        # Upload original EPUB to GCS (`search-data/` prefix) and verify existence + SHA-256
        resolved_epub_filename = filename or f"{book.slug}_vol_{volume_number}.epub"
        epub_meta = StorageService.upload_epub_volume(
            book_id=book.id,
            volume_number=volume_number,
            epub_bytes=epub_bytes,
            original_filename=resolved_epub_filename,
            processing_status="INDEXED",
            db=db,
            volume=volume,
        )
        StorageService.persist_epub_metadata_to_volume(volume, epub_meta)
        if not StorageService.verify_stored_epub_object(
            book_id=book.id,
            volume_number=volume_number,
            expected_sha256=epub_meta.sha256_checksum,
            db=db,
            volume=volume,
        ):
            raise RuntimeError("Uploaded EPUB object failed post-upload existence or SHA-256 verification.")

        # Cleanly remove prior EPUB citations, statements, and pages for this volume on re-upload
        try:
            existing_citations = db.query(Citation).filter(Citation.volume_id == volume.id).all()
            old_stmt_ids = {getattr(c, "statement_id", None) for c in existing_citations if getattr(c, "statement_id", None)}
            if existing_citations:
                try:
                    db.query(Citation).filter(Citation.volume_id == volume.id).delete(synchronize_session=False)
                except Exception:
                    db.query(Citation).filter(Citation.volume_id == volume.id).delete()
            for sid in old_stmt_ids:
                try:
                    db.query(ScholarlyStatement).filter(ScholarlyStatement.id == sid).delete(synchronize_session=False)
                except Exception:
                    db.query(ScholarlyStatement).filter(ScholarlyStatement.id == sid).delete()
        except Exception:
            pass

        try:
            db.query(BookPage).filter(BookPage.volume_id == volume.id).delete(synchronize_session=False)
        except Exception:
            db.query(BookPage).filter(BookPage.volume_id == volume.id).delete()
        db.flush()

        # Resolve clickable Google Drive URL if EPUB was stored on Google Drive
        drive_url = None
        storage_uri = getattr(volume, "epub_storage_path", None) or ""
        if storage_uri.startswith("gdrive://"):
            gdrive_file_id = storage_uri[len("gdrive://"):].split("/", 1)[0].strip()
            if gdrive_file_id:
                drive_url = f"https://drive.google.com/file/d/{gdrive_file_id}/view"

        # Extract verbatim narrator entries with mandatory Anti-Hallucination Gate
        canonical_book_title = (book.title_arabic or book.title_english).strip()
        volume_str = str(volume_number)
        narrator_entries, rejected_entries = EpubService.extract_narrator_entries(
            report=report,
            book_title=canonical_book_title,
            volume=volume_str,
        )

        # Idempotently replace prior narrator_refs rows for this (book_title, volume)
        from backend.models.narrator_ref import NarratorRef

        try:
            db.query(NarratorRef).filter(
                NarratorRef.book_title == canonical_book_title,
                NarratorRef.volume == volume_str,
            ).delete(synchronize_session=False)
        except Exception:
            db.query(NarratorRef).filter(
                NarratorRef.book_title == canonical_book_title,
                NarratorRef.volume == volume_str,
            ).delete()
        db.flush()

        # Bulk-insert narrator_refs in 500-row batches (Render 512 MB RAM safe & fast over Neon)
        batch_size = 500
        for start in range(0, len(narrator_entries), batch_size):
            chunk = narrator_entries[start : start + batch_size]
            db.add_all(
                [
                    NarratorRef(
                        narrator_id=None,
                        book_title=entry.book_title,
                        edition=getattr(book, "edition", None),
                        volume=entry.volume,
                        page=entry.page,
                        entry_no=entry.entry_no,
                        drive_url=drive_url,
                        heading_display=entry.heading_display,
                        heading_norm=entry.heading_norm,
                        body_display=entry.body_display,
                        body_norm=entry.body_norm,
                        ref_hash=entry.ref_hash,
                    )
                    for entry in chunk
                ]
            )
            db.flush()

        total_statements = 0
        total_citations = 0
        narrators_seen = set()

        # Also preserve BookPage indexing for legacy citation-connection & page viewer compatibility
        existing_narrator_count = 0
        try:
            existing_narrator_count = db.query(func.count(Narrator.id)).scalar() or 0
        except Exception:
            existing_narrator_count = 0

        page_batch: List[BookPage] = []
        for page_data in report.pages:
            book_page = BookPage(
                id=str(uuid.uuid4()),
                book_id=book.id,
                volume_id=volume.id,
                pdf_page_number=page_data.page_index,
                printed_page_number=page_data.printed_page_number,
                chapter_title=page_data.chapter_title,
                page_text_arabic=page_data.text_arabic,
                searchable_text=page_data.searchable_text,
                character_count=page_data.character_count,
                quality_score=100,
                is_text_layer_valid=True,
                extraction_method="EPUB",
                ocr_confidence=100,
                needs_manual_review=False,
            )
            if existing_narrator_count > 0:
                db.add(book_page)
                db.flush()
                matched_narrator = cls._match_narrator_on_page(
                    db=db,
                    page_text_arabic=page_data.text_arabic,
                    searchable_text=page_data.searchable_text,
                )
                if matched_narrator:
                    narrators_seen.add(getattr(matched_narrator, "id", None))
                    stmt_cnt, cit_cnt = cls._extract_and_verify_page_statements(
                        db=db,
                        book=book,
                        volume=volume,
                        page=book_page,
                        logs=[],
                    )
                    total_statements += stmt_cnt
                    total_citations += cit_cnt
            else:
                page_batch.append(book_page)
                if len(page_batch) >= batch_size:
                    db.add_all(page_batch)
                    db.flush()
                    page_batch.clear()

        if page_batch:
            db.add_all(page_batch)
            db.flush()

        db.commit()
        db.refresh(volume)

        sample_headings = [e.heading_display[:120] for e in narrator_entries[:5]]

        return EpubUploadResponse(
            book_id=book.id,
            volume_id=volume.id,
            volume_number=volume_number,
            title_arabic=book.title_arabic,
            title_english=book.title_english,
            author_arabic=book.author_arabic,
            author_english=book.author_english,
            total_pages_indexed=len(report.pages),
            chapters_indexed=len(report.chapters_detected),
            entries_indexed=len(narrator_entries),
            sample_headings=sample_headings,
            narrators_matched=len(narrators_seen),
            statements_extracted=total_statements,
            citations_recorded=total_citations,
            epub_storage_uri=volume.epub_storage_path,
            epub_gcs_bucket_name=volume.epub_gcs_bucket_name,
            epub_gcs_object_name=volume.epub_gcs_object_name,
            epub_sha256=volume.epub_sha256,
            epub_file_size_bytes=volume.epub_file_size_bytes,
            epub_original_filename=volume.epub_original_filename,
            storage_backend=volume.epub_storage_backend,
            status="INDEXED",
            message=(
                f"Stored EPUB at {volume.epub_storage_path} and indexed {len(narrator_entries)} searchable "
                f"entries ({len(report.pages)} pages, {len(report.chapters_detected)} chapters"
                + (f", {rejected_entries} rejected by verbatim gate" if rejected_entries else "")
                + ") into Neon `narrator_refs`."
            ),
            indexed_at=datetime.now(timezone.utc),
        )

    @classmethod
    def reindex_epubs_to_narrator_refs(cls, db: Session) -> Dict:
        """
        Re-indexes all previously uploaded EPUB volumes (either from Google Drive / storage
        or from existing `book_pages` with extraction_method='EPUB') directly into `narrator_refs`.
        Allows instant recovery of EPUBs uploaded before the `narrator_refs` table was wired.
        """
        from backend.models.narrator_ref import NarratorRef
        from backend.services.epub_service import EpubExtractionReport, EpubMetadata, EpubPageData

        volumes = db.query(BookVolume).all()
        reindexed_volumes = 0
        total_entries_written = 0
        details: List[Dict] = []

        for vol in volumes:
            has_epub = bool(getattr(vol, "epub_storage_path", None) or getattr(vol, "epub_gcs_object_name", None))
            epub_pages = (
                db.query(BookPage)
                .filter(BookPage.volume_id == vol.id)
                .order_by(BookPage.pdf_page_number.asc())
                .all()
            )
            if not has_epub and not epub_pages:
                continue

            book = db.query(Book).filter(Book.id == vol.book_id).first()
            if not book:
                continue

            canonical_book_title = (book.title_arabic or book.title_english).strip()
            volume_str = str(vol.volume_number)
            drive_url = None
            storage_uri = (getattr(vol, "epub_storage_path", None) or "").strip()
            storage_backend = (getattr(vol, "storage_backend", None) or "").strip().lower()
            obj_name = (getattr(vol, "epub_gcs_object_name", None) or "").strip()
            if storage_uri.startswith("gdrive://"):
                fid = storage_uri[len("gdrive://"):].split("/", 1)[0].strip()
                if fid:
                    drive_url = f"https://drive.google.com/file/d/{fid}/view"
            elif storage_uri.startswith(("https://", "http://")):
                drive_url = storage_uri
            elif storage_backend == "google_drive" and obj_name:
                drive_url = f"https://drive.google.com/file/d/{obj_name}/view"

            report = None
            source_used = "book_pages"
            if has_epub:
                try:
                    raw_epub = StorageService.read_epub_bytes(
                        book_id=book.id,
                        volume_number=vol.volume_number,
                        db=db,
                        volume=vol,
                    )
                    parsed = EpubService.validate_and_extract_epub(
                        epub_bytes=raw_epub,
                        manual_title=book.title_arabic,
                        manual_author=book.author_arabic,
                    )
                    if parsed.status == "ACCEPTED" and parsed.pages:
                        report = parsed
                        source_used = "stored_epub"
                except Exception as exc:
                    logger.warning("Re-index fallback to book_pages for %s vol %s: %s", book.id, vol.volume_number, exc)

            if report is None and epub_pages:
                rebuilt_pages = [
                    EpubPageData(
                        page_index=int(p.pdf_page_number or (i + 1)),
                        printed_page_number=p.printed_page_number,
                        chapter_title=getattr(p, "chapter_title", None),
                        text_arabic=p.page_text_arabic or "",
                        character_count=len(p.page_text_arabic or ""),
                        searchable_text=p.searchable_text or "",
                    )
                    for i, p in enumerate(epub_pages)
                    if (p.page_text_arabic or "").strip()
                ]
                report = EpubExtractionReport(
                    status="ACCEPTED",
                    total_pages=len(rebuilt_pages),
                    chapters_detected=[],
                    total_arabic_characters=sum(p.character_count for p in rebuilt_pages),
                    overall_arabic_ratio=1.0,
                    metadata=EpubMetadata(title=book.title_arabic, creator=book.author_arabic),
                    pages=rebuilt_pages,
                )

            if report is None or not report.pages:
                continue

            entries, _ = EpubService.extract_narrator_entries(
                report=report,
                book_title=canonical_book_title,
                volume=volume_str,
            )
            if not entries:
                continue

            try:
                db.query(NarratorRef).filter(
                    NarratorRef.book_title == canonical_book_title,
                    NarratorRef.volume == volume_str,
                ).delete(synchronize_session=False)
            except Exception:
                db.query(NarratorRef).filter(
                    NarratorRef.book_title == canonical_book_title,
                    NarratorRef.volume == volume_str,
                ).delete()
            db.flush()

            for start in range(0, len(entries), 500):
                chunk = entries[start : start + 500]
                db.add_all(
                    [
                        NarratorRef(
                            narrator_id=None,
                            book_title=e.book_title,
                            edition=getattr(book, "edition", None),
                            volume=e.volume,
                            page=e.page,
                            entry_no=e.entry_no,
                            drive_url=drive_url,
                            heading_display=e.heading_display,
                            heading_norm=e.heading_norm,
                            body_display=e.body_display,
                            body_norm=e.body_norm,
                            ref_hash=e.ref_hash,
                        )
                        for e in chunk
                    ]
                )
                db.flush()

            reindexed_volumes += 1
            total_entries_written += len(entries)
            details.append(
                {
                    "book_id": book.id,
                    "book_title": canonical_book_title,
                    "volume": volume_str,
                    "entries_indexed": len(entries),
                    "source": source_used,
                }
            )

        db.commit()
        return {
            "status": "completed",
            "volumes_reindexed": reindexed_volumes,
            "total_entries_indexed": total_entries_written,
            "details": details,
        }

    @classmethod
    def save_pdf_to_customer_library(
        cls,
        db: Session,
        pdf_bytes: bytes,
        title_arabic: str,
        title_english: str,
        author_arabic: str,
        author_english: str,
        volume_number: int = 1,
        book_id: Optional[str] = None,
        filename: Optional[str] = None,
        author_death_year_hijri: Optional[int] = None,
    ) -> BookVolume:
        """
        Image-Based PDF – Customer Library Only:
        - Uploads original PDF to GCS under `digital-library/` prefix and verifies object existence.
        - Stores PDF metadata independently in PostgreSQL (`volume.pdf_*` / PDF columns), never overwriting `volume.epub_*`.
        - Does NOT run OCR, text extraction, narrator identification, or search indexing into BookPage!
        - Preserves all existing indexed EPUB pages, citations, statements, and EPUB storage metadata.
        """
        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF upload: file must contain a valid %PDF- header.")

        # Determine physical PDF page count without running OCR or text extraction
        total_pdf_pages = PdfValidationService.count_pdf_pages_without_ocr(pdf_bytes)

        resolved_book_id = book_id or _slugify(title_english)
        book = db.query(Book).filter(Book.id == resolved_book_id).first()
        if not book:
            book = db.query(Book).filter(Book.slug == _slugify(title_english)).first()

        if not book:
            book = Book(
                id=resolved_book_id,
                slug=_slugify(title_english),
                title_arabic=title_arabic.strip(),
                title_english=title_english.strip(),
                author_arabic=author_arabic.strip(),
                author_english=author_english.strip(),
                author_death_year_hijri=author_death_year_hijri,
                total_volumes=max(1, volume_number),
                is_verified=True,
            )
            db.add(book)
            db.flush()
        else:
            if volume_number > int(getattr(book, "total_volumes", 1) or 1):
                book.total_volumes = volume_number
            db.flush()

        resolved_filename = filename or f"{book.id}_vol_{volume_number}.pdf"

        # Upload PDF to StorageService under `digital-library/` prefix
        stored_meta = StorageService.upload_pdf_volume(
            book_id=book.id,
            volume_number=volume_number,
            pdf_bytes=pdf_bytes,
            original_filename=resolved_filename,
            processing_status="READY",
            db=db,
        )

        volume = db.query(BookVolume).filter(
            BookVolume.book_id == book.id,
            BookVolume.volume_number == volume_number,
        ).first()

        if not volume:
            volume = BookVolume(
                id=str(uuid.uuid4()),
                book_id=book.id,
                volume_number=volume_number,
                volume_title=f"Volume {volume_number}",
                total_pages=total_pdf_pages,
                pdf_total_pages=total_pdf_pages,
                pdf_processing_status="READY",
                processing_status="READY",
            )
            StorageService.persist_metadata_to_volume(volume, stored_meta)
            db.add(volume)
        else:
            StorageService.persist_metadata_to_volume(volume, stored_meta)
            volume.pdf_total_pages = total_pdf_pages
            volume.total_pages = total_pdf_pages
            volume.pdf_processing_status = "READY"
            volume.processing_status = "READY"

        db.flush()

        if not StorageService.verify_stored_object(
            book_id=book.id,
            volume_number=volume_number,
            expected_sha256=stored_meta.sha256_checksum,
            db=db,
            volume=volume,
        ):
            raise RuntimeError("Uploaded Customer Library PDF failed post-upload existence or SHA-256 verification.")

        db.commit()
        db.refresh(volume)
        return volume

