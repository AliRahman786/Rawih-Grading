import asyncio
import hashlib
import logging
import os
import re
import tempfile
import uuid as _uuid
from typing import List, Optional, Tuple
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status
try:
    from fastapi import BackgroundTasks, File, Form, UploadFile
except ImportError:
    BackgroundTasks = object
    File = Form = lambda *a, **kw: None
    UploadFile = object

try:
    import aiofiles
    _HAS_AIOFILES = True
except ImportError:
    aiofiles = None  # type: ignore
    _HAS_AIOFILES = False

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.index_job import IndexJob
except ImportError:
    Session = None
    get_db = lambda: None
    Book = BookPage = BookVolume = IndexJob = None

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.book import BookCreate, BookVolumeRead
from backend.schemas.epub import EpubUploadResponse
from backend.schemas.index_job import AdminJobStatusResponse, AdminUploadAcceptedResponse
from backend.schemas.pdf_upload import (
    PdfUploadMetadata,
    PdfUploadResponse,
    PdfValidationReport,
)
from backend.schemas.user import UserProfileResponse
from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.pdf_validator import MAX_PDF_SIZE_BYTES, PdfValidationService
from backend.services.storage_service import StorageService
from backend.workers.streaming_epub_worker import (
    build_progress_payload,
    process_admin_upload_job,
    serialize_job_status,
)

logger = logging.getLogger("rawihgrading.admin_upload")
router = APIRouter()

MAX_PDF_UPLOAD_BYTES = MAX_PDF_SIZE_BYTES
CHUNK_READ_SIZE_BYTES = 1024 * 1024  # 1 MB streaming read chunks


async def read_upload_file_chunked(
    file: UploadFile,
    max_bytes: int = MAX_PDF_UPLOAD_BYTES,
    chunk_size: int = CHUNK_READ_SIZE_BYTES,
) -> bytes:
    """
    Reads an uploaded PDF in bounded chunks rather than an unbounded read,
    enforcing the maximum upload size limit (HTTP 413) before memory exhaustion.
    """
    buffer = bytearray()
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Uploaded PDF exceeds maximum size limit of {max_bytes // (1024 * 1024)} MB.",
            )
    return bytes(buffer)


def slugify(text: str) -> str:
    clean = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    slug = re.sub(r"[-\s]+", "-", clean)
    return slug[:100] if slug else "arabic-reference-book"


@router.get(
    "/storage-status",
    summary="Verify Cloud & Local PDF Storage Operational Status (Admin Only)",
    description="Executes an end-to-end operational probe of Google Cloud Storage or the local storage adapter."
)
def get_storage_operational_status(
    perform_roundtrip: bool = True,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Optional[Session] = Depends(get_db)
):
    return StorageService.verify_operational_status(perform_roundtrip=perform_roundtrip, db=db)


@router.post(
    "/validate",
    response_model=PdfValidationReport,
    status_code=status.HTTP_200_OK,
    summary="Dry-Run PDF & Arabic Text Layer / OCR Validation",
    description="Inspects a PDF file and returns a detailed quality report without saving to database."
)
async def validate_pdf_dry_run(
    file: UploadFile = File(..., description="Arabic reference book PDF file"),
    enable_ocr: bool = Form(True, description="Attempt Arabic OCR on scanned or mixed pages"),
    current_admin: UserProfileResponse = Depends(require_admin),
):
    filename = getattr(file, "filename", None) or "uploaded_book.pdf"
    file_bytes = await read_upload_file_chunked(file)
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )
    report, _ = PdfValidationService.validate_and_extract_detailed(
        file_bytes=file_bytes,
        filename=filename,
        enable_ocr=enable_ocr,
    )
    return report


validate_pdf_only = validate_pdf_dry_run


import os


def _unwrap_form(val, default=None):
    """Unwraps FastAPI Form(...) default objects when endpoint functions are invoked directly in unit tests."""
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    return getattr(val, "default", default)


@router.post(
    "/upload",
    response_model=PdfUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Admin Upload & Index Arabic Book PDF",
    description=(
        "Canonical multipart PDF upload endpoint compatible with both Android (`book_title_arabic`, "
        "`book_title_english`, `book_id`) and web admin clients (`title_arabic`, `title_english`, `number_of_volumes`)."
    ),
)
async def upload_and_index_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Arabic reference book PDF file"),
    book_id: Optional[str] = Form(None, description="Optional canonical Book ID"),
    title_arabic: Optional[str] = Form(None, description="Arabic book title"),
    book_title_arabic: Optional[str] = Form(None, description="Android alias for Arabic book title"),
    title_english: Optional[str] = Form(None, description="English transliterated title"),
    book_title_english: Optional[str] = Form(None, description="Android alias for English transliterated title"),
    author_arabic: str = Form(..., description="Author name in Arabic"),
    author_english: str = Form(..., description="Author name in English"),
    volume_number: int = Form(1, ge=1, description="Volume number (1-based)"),
    number_of_volumes: int = Form(1, ge=1, description="Total number of volumes in the work"),
    total_volumes: Optional[int] = Form(None, ge=1, description="Alias for total number of volumes"),
    author_death_year_hijri: Optional[int] = Form(None, description="Author Hijri death year"),
    publisher: Optional[str] = Form(None, description="Publisher name"),
    editor: Optional[str] = Form(None, description="Tahqiq / Muhaqqiq"),
    edition: Optional[str] = Form(None, description="Edition info"),
    publication_year: Optional[int] = Form(None, description="Publication year"),
    copyright_info: Optional[str] = Form(None, description="Copyright info"),
    description: Optional[str] = Form(None, description="Book description"),
    enable_ocr: bool = Form(True, description="Enable Arabic OCR on scanned or mixed pages"),
    retain_unreadable_pages_for_review: bool = Form(False, description="Retain unreadable scanned pages flagged for manual review"),
    run_in_background: bool = Form(False, description="Stage upload in GCS and execute OCR/indexing in a background worker"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    filename = getattr(file, "filename", None)
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename.",
        )

    book_id = _unwrap_form(book_id, None)
    title_arabic = _unwrap_form(title_arabic, None)
    book_title_arabic = _unwrap_form(book_title_arabic, None)
    title_english = _unwrap_form(title_english, None)
    book_title_english = _unwrap_form(book_title_english, None)
    author_arabic = _unwrap_form(author_arabic, "")
    author_english = _unwrap_form(author_english, "")
    volume_number = _unwrap_form(volume_number, 1)
    number_of_volumes = _unwrap_form(number_of_volumes, 1)
    total_volumes = _unwrap_form(total_volumes, None)
    author_death_year_hijri = _unwrap_form(author_death_year_hijri, None)
    publisher = _unwrap_form(publisher, None)
    editor = _unwrap_form(editor, None)
    edition = _unwrap_form(edition, None)
    publication_year = _unwrap_form(publication_year, None)
    copyright_info = _unwrap_form(copyright_info, None)
    description = _unwrap_form(description, None)
    enable_ocr = bool(_unwrap_form(enable_ocr, True))
    retain_unreadable_pages_for_review = bool(_unwrap_form(retain_unreadable_pages_for_review, False))
    run_in_background = bool(_unwrap_form(run_in_background, False))

    resolved_title_arabic = (title_arabic or book_title_arabic or "").strip()
    resolved_title_english = (title_english or book_title_english or "").strip()
    resolved_author_arabic = (author_arabic or "").strip()
    resolved_author_english = (author_english or "").strip()
    resolved_volume_number = int(volume_number) if isinstance(volume_number, int) and volume_number >= 1 else 1
    base_total_vols = (
        int(total_volumes)
        if isinstance(total_volumes, int) and total_volumes >= 1
        else (int(number_of_volumes) if isinstance(number_of_volumes, int) and number_of_volumes >= 1 else 1)
    )
    resolved_total_volumes = max(base_total_vols, resolved_volume_number)

    if not resolved_title_arabic or not resolved_title_english:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both Arabic and English book titles ('title_arabic'/'book_title_arabic' and 'title_english'/'book_title_english') are required.",
        )
    if not resolved_author_arabic or not resolved_author_english:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both Arabic and English author names ('author_arabic' and 'author_english') are required.",
        )

    file_bytes = await read_upload_file_chunked(file)
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )

    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PostgreSQL database session is unavailable; cannot persist book upload.",
        )

    slug = slugify(resolved_title_english)
    book_in = BookCreate(
        slug=slug,
        title_arabic=resolved_title_arabic,
        title_english=resolved_title_english,
        author_arabic=resolved_author_arabic,
        author_english=resolved_author_english,
        author_death_year_hijri=author_death_year_hijri,
        edition=edition,
        publisher=publisher,
        editor=editor,
        publication_year=publication_year,
        copyright_info=copyright_info,
        total_volumes=resolved_total_volumes,
        is_verified=True,
        description=description,
    )

    try:
        if run_in_background:
            staged_resp, job_id = BookIndexingPipeline.stage_upload_for_background_indexing(
                db=db,
                book_in=book_in,
                volume_number=resolved_volume_number,
                pdf_bytes=file_bytes,
                filename=filename,
                initiated_by_user_id=current_admin.id,
                explicit_book_id=book_id,
            )
            # In external worker mode (default for multi-container production), the independent
            # worker service (`python -m backend.workers.worker_service`) claims and processes
            # 'pending' IndexJob records from PostgreSQL. In 'inline' mode, fallback to BackgroundTasks.
            worker_mode = os.getenv("RAWIH_WORKER_MODE", "external").strip().lower()
            if worker_mode == "inline" and background_tasks is not None and hasattr(background_tasks, "add_task"):
                from backend.workers.tasks import execute_pdf_indexing_job
                background_tasks.add_task(
                    execute_pdf_indexing_job,
                    job_id=job_id,
                    enable_ocr=enable_ocr,
                    retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
                )
            return staged_resp

        return BookIndexingPipeline.run_indexing_pipeline(
            db=db,
            book_in=book_in,
            volume_number=resolved_volume_number,

            pdf_bytes=file_bytes,
            filename=filename,
            initiated_by_user_id=current_admin.id,
            explicit_book_id=book_id,
            enable_ocr=enable_ocr,
            retain_unreadable_pages_for_review=retain_unreadable_pages_for_review,
        )
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    except RuntimeError as storage_err:
        logger.error(f"Cloud storage failure during PDF upload '{filename}': {storage_err}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(storage_err),
        )
    except Exception as exc:
        logger.error(f"Unexpected database/pipeline error during PDF upload '{filename}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to persist and index PDF volume: {str(exc)}",
        )


upload_and_process_pdf = upload_and_index_pdf


@router.post(
    "/epub/upload",
    response_model=AdminUploadAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Non-Blocking Arabic EPUB Upload & Multi-Volume Streaming Indexer (Admin Only)",
    description=(
        "EPUB – Search Engine Only: Streams an uploaded single-volume or combined multi-volume "
        "Arabic EPUB directly to `/tmp/` in 1 MB chunks, queues an `IndexJob` row in Neon PostgreSQL, "
        "schedules the synchronous streaming background worker, and immediately returns HTTP 202 Accepted."
    ),
)
async def upload_and_index_epub(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="Arabic reference book EPUB file"),
    title_arabic: str = Form(..., description="Canonical Arabic title"),
    title_english: str = Form(..., description="English transliterated title"),
    author_arabic: str = Form(..., description="Author's name in Arabic"),
    author_english: str = Form(..., description="Author's name in English"),
    volume_number: Optional[int] = Form(None, description="Volume number (optional when is_multi_volume is true)"),
    is_multi_volume: bool = Form(False, description="Auto-detect all volumes inside a combined multi-volume EPUB"),
    book_id: Optional[str] = Form(None, description="Optional explicit book slug or ID"),
    author_death_year_hijri: Optional[int] = Form(None, description="Author death year (Hijri)"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    volume_number = _unwrap_form(volume_number, None)
    is_multi_volume = bool(_unwrap_form(is_multi_volume, False))
    book_id = _unwrap_form(book_id, None)
    author_death_year_hijri = _unwrap_form(author_death_year_hijri, None)
    title_arabic = (_unwrap_form(title_arabic, "") or "").strip()
    title_english = (_unwrap_form(title_english, "") or "").strip()
    author_arabic = (_unwrap_form(author_arabic, "") or "").strip()
    author_english = (_unwrap_form(author_english, "") or "").strip()

    filename = getattr(file, "filename", None) or "book.epub"
    if not (filename.lower().endswith(".epub") or filename.lower().endswith(".zip")):
        try:
            await file.close()
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must be a valid .epub archive.",
        )

    if not is_multi_volume:
        if volume_number is None:
            volume_number = 1
        elif int(volume_number) < 1:
            try:
                await file.close()
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="'volume_number' must be >= 1 when 'is_multi_volume' is false.",
            )
        else:
            volume_number = int(volume_number)
    else:
        volume_number = None

    if db is None:
        try:
            await file.close()
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is unavailable.",
        )

    clean_book_id = (book_id or "").strip() or None
    if clean_book_id is not None:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", clean_book_id) or ".." in clean_book_id:
            try:
                await file.close()
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid 'book_id': only letters, digits, hyphens, underscores, and dots (no '..') are permitted.",
            )

    epub_tmp_path: Optional[str] = None
    try:
        # Stream .epub to /tmp in 1 MB chunks (never calls await file.read() into RAM)
        epub_tmp_path, epub_size, epub_sha, epub_orig_name = await stream_upload_to_tmp(
            file,
            suffix=".epub",
            expected_magic=b"PK",
            file_label="EPUB",
        )

        # Resolve or create canonical Book record
        book = None
        if clean_book_id:
            book = db.query(Book).filter(Book.id == clean_book_id).first()
            if not book:
                book = db.query(Book).filter(Book.slug == clean_book_id).first()
        if not book and title_english:
            book = db.query(Book).filter(Book.slug == slugify(title_english)).first()

        if not book:
            if not title_arabic or not title_english or not author_arabic or not author_english:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Arabic/English title and author fields are required when creating a new book.",
                )
            resolved_slug = slugify(title_english)
            assigned_id = clean_book_id or resolved_slug
            if db.query(Book).filter(Book.id == assigned_id).first():
                assigned_id = f"{assigned_id}-{_uuid.uuid4().hex[:6]}"
            if db.query(Book).filter(Book.slug == resolved_slug).first():
                resolved_slug = f"{resolved_slug}-{_uuid.uuid4().hex[:6]}"

            book = Book(
                id=assigned_id,
                slug=resolved_slug,
                title_arabic=title_arabic,
                title_english=title_english,
                author_arabic=author_arabic,
                author_english=author_english,
                author_death_year_hijri=author_death_year_hijri,
                total_volumes=max(1, int(volume_number or 1)),
                is_verified=False,
            )
            db.add(book)
            db.flush()
        else:
            if volume_number and volume_number > int(getattr(book, "total_volumes", 1) or 1):
                book.total_volumes = volume_number
            db.flush()

        job_id = str(_uuid.uuid4())
        job = IndexJob(
            id=job_id,
            book_id=book.id,
            volume_id=None,
            initiated_by_user_id=getattr(current_admin, "id", None),
            status="queued",
            retry_count=0,
            max_retries=3,
            total_pages_detected=0,
            pages_processed=0,
            ocr_pages_processed=0,
            pages_needing_manual_review=0,
            statements_extracted=0,
            overall_quality_score=100,
            processing_log=build_progress_payload(
                job_type="unified_admin_upload",
                is_multi_volume=is_multi_volume,
                volumes_detected=0,
                detected_volumes=[],
                current_volume=1 if is_multi_volume else volume_number,
                chapters_processed=0,
                total_chapters=0,
                pages_indexed=0,
                entries_indexed=0,
                has_epub=True,
                has_pdf=False,
                message="Queued for streaming EPUB background indexing.",
            ),
        )
        db.add(job)
        db.commit()

        # Schedule synchronous `def` worker in Starlette threadpool (zero event-loop blocking)
        background_tasks.add_task(
            process_admin_upload_job,
            job_id=job_id,
            book_id=book.id,
            is_multi_volume=is_multi_volume,
            volume_number=volume_number,
            epub_tmp_path=epub_tmp_path,
            epub_original_filename=epub_orig_name,
            epub_sha256=epub_sha,
            epub_size_bytes=epub_size,
            pdf_tmp_path=None,
        )

        return AdminUploadAcceptedResponse(
            job_id=job_id,
            book_id=book.id,
            status="queued",
            is_multi_volume=is_multi_volume,
            volume_number=volume_number,
            has_epub=True,
            has_pdf=False,
            message=(
                "Combined multi-volume EPUB queued for streaming auto-detection & indexing."
                if is_multi_volume
                else "Single-volume EPUB queued for streaming background indexing."
            ),
        )
    except HTTPException:
        _safe_unlink(epub_tmp_path)
        raise
    except Exception as exc:
        _safe_unlink(epub_tmp_path)
        try:
            db.rollback()
        except Exception:
            pass
        logger.exception("Failed to queue EPUB upload '%s': %s", filename, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue EPUB indexing job: {type(exc).__name__}: {str(exc)[:240]}",
        )


@router.post(
    "/epub/reindex",
    status_code=status.HTTP_200_OK,
    summary="Re-Index Previously Uploaded EPUB Volumes into Search Engine (Admin Only)",
    description=(
        "Reads all previously uploaded EPUB volumes from Google Drive / storage (or existing `book_pages`) "
        "and populates `narrator_refs` so every uploaded EPUB is immediately searchable via GET /api/v1/search."
    ),
)
def reindex_existing_epubs(
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is unavailable.",
        )
    try:
        return BookIndexingPipeline.reindex_epubs_to_narrator_refs(db=db)
    except Exception as exc:
        logger.error(f"Failed to re-index EPUB volumes: {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to re-index EPUB volumes: {str(exc)}",
        )


@router.post(
    "/library",
    response_model=BookVolumeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload PDF to Customer Library (Digital Reading Only, No OCR)",
    description=(
        "Image-Based PDF – Customer Library Only: Uploads an original reference PDF exclusively "
        "for digital reading. Does NOT process PDF through OCR or include its content in the "
        "narrator search engine. Keeps PDFs separate from the search and indexing pipeline."
    )
)
async def upload_pdf_to_customer_library(
    file: UploadFile = File(..., description="Arabic reference book PDF for customer digital reading"),
    title_arabic: str = Form(..., description="Canonical Arabic title"),
    title_english: str = Form(..., description="English transliterated title"),
    author_arabic: str = Form(..., description="Author's name in Arabic"),
    author_english: str = Form(..., description="Author's name in English"),
    volume_number: int = Form(1, description="Volume number"),
    book_id: Optional[str] = Form(None, description="Optional book slug/ID"),
    author_death_year_hijri: Optional[int] = Form(None, description="Author death year (Hijri)"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    filename = getattr(file, "filename", None) or "volume.pdf"
    file_bytes = await read_upload_file_chunked(file)
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )

    try:
        volume = BookIndexingPipeline.save_pdf_to_customer_library(
            db=db,
            pdf_bytes=file_bytes,
            title_arabic=title_arabic,
            title_english=title_english,
            author_arabic=author_arabic,
            author_english=author_english,
            volume_number=volume_number,
            book_id=book_id,
            filename=filename,
            author_death_year_hijri=author_death_year_hijri,
        )
        return BookVolumeRead.model_validate(volume)
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        )
    except RuntimeError as storage_err:
        logger.error(f"Cloud storage failure during Customer Library PDF upload '{filename}': {storage_err}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(storage_err),
        )
    except Exception as exc:
        logger.error(f"Failed to store PDF for customer library '{filename}': {exc}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save PDF to Customer Library: {str(exc)}",
        )


# =============================================================================
# Non-Blocking Unified Admin Upload & Live Background Job Polling API
# Mounted at `/api/v1/admin` in backend/api/v1/router.py:
#   - POST /api/v1/admin/upload       (HTTP 202 Accepted)
#   - GET  /api/v1/admin/jobs/{job_id}
#   - GET  /api/v1/admin/jobs
# =============================================================================

admin_router = APIRouter()

STREAM_UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB chunks (zero full-file RAM buffering)
MAX_STREAM_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB cap for 35+ volume combined EPUBs / large PDFs


def _safe_unlink(path: Optional[str]) -> None:
    if path:
        try:
            if os.path.exists(path):
                os.unlink(path)
        except OSError:
            pass


def _write_bytes_sync(fh, data: bytes) -> None:
    fh.write(data)


async def stream_upload_to_tmp(
    upload_file: UploadFile,
    *,
    suffix: str,
    expected_magic: bytes,
    file_label: str,
    max_bytes: int = MAX_STREAM_UPLOAD_BYTES,
    chunk_size: int = STREAM_UPLOAD_CHUNK_BYTES,
) -> Tuple[str, int, str, str]:
    """
    Streams an incoming FastAPI `UploadFile` directly to a unique server-generated file
    inside `/tmp/` in 1 MB chunks using `aiofiles` (or non-blocking thread writes),
    verifying magic bytes on the first chunk, computing incremental SHA-256, enforcing
    size limits, and ALWAYS closing the `UploadFile` immediately after streaming.

    Returns: (tmp_path, total_bytes, sha256_hex, original_filename)
    """
    original_filename = os.path.basename((getattr(upload_file, "filename", None) or f"upload{suffix}").replace("\\", "/"))
    tmp_dir = tempfile.gettempdir()
    tmp_path = os.path.join(tmp_dir, f"rawih_upload_{_uuid.uuid4().hex}{suffix}")

    hasher = hashlib.sha256()
    total_bytes = 0
    first_chunk_checked = False

    try:
        if _HAS_AIOFILES and aiofiles is not None:
            async with aiofiles.open(tmp_path, "wb") as out_file:
                while True:
                    chunk = await upload_file.read(chunk_size)
                    if not chunk:
                        break
                    if not first_chunk_checked:
                        first_chunk_checked = True
                        if expected_magic and not chunk.startswith(expected_magic):
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f"Uploaded {file_label} does not have a valid file header.",
                            )
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"Uploaded {file_label} exceeds maximum size limit of {max_bytes // (1024 * 1024)} MB.",
                        )
                    hasher.update(chunk)
                    await out_file.write(chunk)
        else:
            with open(tmp_path, "wb") as out_file:
                while True:
                    chunk = await upload_file.read(chunk_size)
                    if not chunk:
                        break
                    if not first_chunk_checked:
                        first_chunk_checked = True
                        if expected_magic and not chunk.startswith(expected_magic):
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f"Uploaded {file_label} does not have a valid file header.",
                            )
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"Uploaded {file_label} exceeds maximum size limit of {max_bytes // (1024 * 1024)} MB.",
                        )
                    hasher.update(chunk)
                    await asyncio.to_thread(_write_bytes_sync, out_file, chunk)

        if total_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Uploaded {file_label} file is empty.",
            )

        return tmp_path, total_bytes, hasher.hexdigest(), original_filename
    except Exception:
        _safe_unlink(tmp_path)
        raise
    finally:
        try:
            await upload_file.close()
        except Exception:
            pass


@admin_router.post(
    "/upload",
    response_model=AdminUploadAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Non-Blocking Admin Upload (Single or Combined Multi-Volume EPUB + Optional PDF)",
    description=(
        "Streams uploaded EPUB and/or optional PDF files in 1 MB chunks to `/tmp/`, "
        "creates a queued `IndexJob` record in Neon PostgreSQL, schedules a synchronous "
        "streaming background worker thread, and immediately returns HTTP 202 Accepted."
    ),
)
async def unified_admin_upload(
    background_tasks: BackgroundTasks,
    epub_file: Optional[UploadFile] = File(None, description="Optional Arabic EPUB file (single-volume or combined multi-volume)"),
    pdf_file: Optional[UploadFile] = File(None, description="Optional Digital Library PDF file (zero OCR)"),
    volume_number: Optional[int] = Form(None, description="Volume number (required when is_multi_volume is false)"),
    is_multi_volume: bool = Form(False, description="Auto-detect volumes inside a combined multi-volume EPUB"),
    title_arabic: Optional[str] = Form(None, description="Canonical Arabic book title"),
    title_english: Optional[str] = Form(None, description="English transliterated book title"),
    author_arabic: Optional[str] = Form(None, description="Author name in Arabic"),
    author_english: Optional[str] = Form(None, description="Author name in English"),
    book_id: Optional[str] = Form(None, description="Optional existing or explicit book ID / slug"),
    author_death_year_hijri: Optional[int] = Form(None, description="Author Hijri death year (optional)"),
    edition: Optional[str] = Form(None, description="Edition info (optional)"),
    publisher: Optional[str] = Form(None, description="Publisher info (optional)"),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    # Unwrap Form defaults if invoked directly in unit tests
    volume_number = _unwrap_form(volume_number, None)
    is_multi_volume = bool(_unwrap_form(is_multi_volume, False))
    title_arabic = _unwrap_form(title_arabic, None)
    title_english = _unwrap_form(title_english, None)
    author_arabic = _unwrap_form(author_arabic, None)
    author_english = _unwrap_form(author_english, None)
    book_id = _unwrap_form(book_id, None)
    author_death_year_hijri = _unwrap_form(author_death_year_hijri, None)
    edition = _unwrap_form(edition, None)
    publisher = _unwrap_form(publisher, None)

    # Normalize unselected browser file inputs (empty filename) to None
    if epub_file is not None and not (getattr(epub_file, "filename", None) or "").strip():
        try:
            await epub_file.close()
        except Exception:
            pass
        epub_file = None
    if pdf_file is not None and not (getattr(pdf_file, "filename", None) or "").strip():
        try:
            await pdf_file.close()
        except Exception:
            pass
        pdf_file = None

    if epub_file is None and pdf_file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one of 'epub_file' or 'pdf_file' must be uploaded.",
        )

    if is_multi_volume and epub_file is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Combined Multi-Volume mode requires an EPUB file ('epub_file').",
        )

    if not is_multi_volume:
        if volume_number is None or int(volume_number) < 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="'volume_number' (>= 1) is required when 'is_multi_volume' is false.",
            )
        volume_number = int(volume_number)
    else:
        volume_number = None

    if epub_file is not None:
        ep_name = (epub_file.filename or "").lower()
        if not (ep_name.endswith(".epub") or ep_name.endswith(".zip")):
            try:
                await epub_file.close()
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="EPUB upload must have a .epub or .zip extension.",
            )

    if pdf_file is not None:
        pdf_name = (pdf_file.filename or "").lower()
        if not pdf_name.endswith(".pdf"):
            try:
                await pdf_file.close()
            except Exception:
                pass
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="PDF upload must have a .pdf extension.",
            )

    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is unavailable.",
        )

    # Stream files in 1 MB chunks to /tmp/ (never load full files into RAM)
    epub_tmp_path: Optional[str] = None
    epub_size: Optional[int] = None
    epub_sha: Optional[str] = None
    epub_orig_name: Optional[str] = None

    pdf_tmp_path: Optional[str] = None
    pdf_size: Optional[int] = None
    pdf_sha: Optional[str] = None
    pdf_orig_name: Optional[str] = None

    try:
        if epub_file is not None:
            epub_tmp_path, epub_size, epub_sha, epub_orig_name = await stream_upload_to_tmp(
                epub_file,
                suffix=".epub",
                expected_magic=b"PK",
                file_label="EPUB",
            )
        if pdf_file is not None:
            pdf_tmp_path, pdf_size, pdf_sha, pdf_orig_name = await stream_upload_to_tmp(
                pdf_file,
                suffix=".pdf",
                expected_magic=b"%PDF-",
                file_label="PDF",
            )

        # Resolve or create canonical Book record quickly in DB
        clean_book_id = (book_id or "").strip() or None
        if clean_book_id is not None:
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", clean_book_id) or ".." in clean_book_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Invalid 'book_id': only letters, digits, hyphens, underscores, and dots (no '..') are permitted.",
                )
        clean_title_ar = (title_arabic or "").strip()
        clean_title_en = (title_english or "").strip()
        clean_author_ar = (author_arabic or "").strip()
        clean_author_en = (author_english or "").strip()

        book = None
        if clean_book_id:
            book = db.query(Book).filter(Book.id == clean_book_id).first()
            if not book:
                book = db.query(Book).filter(Book.slug == clean_book_id).first()
        if not book and clean_title_en:
            book = db.query(Book).filter(Book.slug == slugify(clean_title_en)).first()

        if not book:
            if not clean_title_ar or not clean_title_en or not clean_author_ar or not clean_author_en:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "Creating a new book requires 'title_arabic', 'title_english', "
                        "'author_arabic', and 'author_english' (or provide an existing 'book_id')."
                    ),
                )
            resolved_slug = slugify(clean_title_en)
            assigned_id = clean_book_id or resolved_slug
            # Avoid slug/id collision if another book already owns resolved_slug
            if db.query(Book).filter(Book.id == assigned_id).first():
                assigned_id = f"{assigned_id}-{_uuid.uuid4().hex[:6]}"
            if db.query(Book).filter(Book.slug == resolved_slug).first():
                resolved_slug = f"{resolved_slug}-{_uuid.uuid4().hex[:6]}"

            book = Book(
                id=assigned_id,
                slug=resolved_slug,
                title_arabic=clean_title_ar,
                title_english=clean_title_en,
                author_arabic=clean_author_ar,
                author_english=clean_author_en,
                author_death_year_hijri=author_death_year_hijri,
                edition=edition,
                publisher=publisher,
                total_volumes=max(1, int(volume_number or 1)),
                is_verified=False,
            )
            db.add(book)
            db.flush()
        else:
            if volume_number and volume_number > int(getattr(book, "total_volumes", 1) or 1):
                book.total_volumes = volume_number
            if edition and not book.edition:
                book.edition = edition
            if publisher and not book.publisher:
                book.publisher = publisher
            db.flush()

        # Insert queued IndexJob record and commit BEFORE scheduling background task
        job_id = str(_uuid.uuid4())
        job = IndexJob(
            id=job_id,
            book_id=book.id,
            volume_id=None,
            initiated_by_user_id=getattr(current_admin, "id", None),
            status="queued",
            retry_count=0,
            max_retries=3,
            total_pages_detected=0,
            pages_processed=0,
            ocr_pages_processed=0,
            pages_needing_manual_review=0,
            statements_extracted=0,
            overall_quality_score=100,
            processing_log=build_progress_payload(
                job_type="unified_admin_upload",
                is_multi_volume=is_multi_volume,
                volumes_detected=0,
                detected_volumes=[],
                current_volume=1 if is_multi_volume else volume_number,
                chapters_processed=0,
                total_chapters=0,
                pages_indexed=0,
                entries_indexed=0,
                has_epub=epub_tmp_path is not None,
                has_pdf=pdf_tmp_path is not None,
                message="Queued for streaming background processing.",
            ),
        )
        db.add(job)
        db.commit()

        # Schedule synchronous `def` worker in Starlette threadpool (never blocks async event loop)
        background_tasks.add_task(
            process_admin_upload_job,
            job_id=job_id,
            book_id=book.id,
            is_multi_volume=is_multi_volume,
            volume_number=volume_number,
            epub_tmp_path=epub_tmp_path,
            epub_original_filename=epub_orig_name,
            epub_sha256=epub_sha,
            epub_size_bytes=epub_size,
            pdf_tmp_path=pdf_tmp_path,
            pdf_original_filename=pdf_orig_name,
            pdf_sha256=pdf_sha,
            pdf_size_bytes=pdf_size,
        )

        return AdminUploadAcceptedResponse(
            job_id=job_id,
            book_id=book.id,
            status="queued",
            is_multi_volume=is_multi_volume,
            volume_number=volume_number,
            has_epub=epub_tmp_path is not None,
            has_pdf=pdf_tmp_path is not None,
            message=(
                "Combined multi-volume EPUB queued for streaming background indexing."
                if is_multi_volume
                else "Upload accepted and queued for background processing."
            ),
        )
    except HTTPException:
        _safe_unlink(epub_tmp_path)
        _safe_unlink(pdf_tmp_path)
        raise
    except Exception as exc:
        _safe_unlink(epub_tmp_path)
        _safe_unlink(pdf_tmp_path)
        try:
            db.rollback()
        except Exception:
            pass
        logger.exception("Failed to stage admin upload: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue upload job: {type(exc).__name__}: {str(exc)[:240]}",
        )


@admin_router.get(
    "/jobs/{job_id}",
    response_model=AdminJobStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll Live Admin Upload / Indexing Job Progress",
    description=(
        "Returns real-time status ('queued', 'processing', 'completed', 'failed'), "
        "detected volumes count, processed/total chapters, pages indexed, and any error message."
    ),
)
def get_admin_job_status(
    job_id: str,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is unavailable.",
        )
    job = db.query(IndexJob).filter(IndexJob.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Admin indexing job '{job_id}' not found.",
        )
    return AdminJobStatusResponse(**serialize_job_status(job))


@admin_router.get(
    "/jobs",
    response_model=List[AdminJobStatusResponse],
    status_code=status.HTTP_200_OK,
    summary="List Recent Admin Upload & Indexing Jobs",
    description="Returns the most recent background upload/indexing jobs for the Admin Portal.",
)
def list_admin_jobs(
    limit: int = 20,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is unavailable.",
        )
    safe_limit = max(1, min(int(limit or 20), 100))
    jobs = db.query(IndexJob).order_by(IndexJob.created_at.desc()).limit(safe_limit).all()
    return [AdminJobStatusResponse(**serialize_job_status(j)) for j in jobs]


