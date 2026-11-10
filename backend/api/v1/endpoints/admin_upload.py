import logging
import re
from typing import Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status
try:
    from fastapi import BackgroundTasks, File, Form, UploadFile
except ImportError:
    BackgroundTasks = object
    File = Form = lambda *a, **kw: None
    UploadFile = object

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.book import Book, BookPage, BookVolume
except ImportError:
    Session = None
    get_db = lambda: None
    Book = BookPage = BookVolume = None

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.book import BookCreate
from backend.schemas.pdf_upload import (
    PdfUploadMetadata,
    PdfUploadResponse,
    PdfValidationReport,
)
from backend.schemas.user import UserProfileResponse
from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.pdf_validator import MAX_PDF_SIZE_BYTES, PdfValidationService
from backend.services.storage_service import StorageService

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
    background_tasks: Optional[BackgroundTasks] = None,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db),
):
    filename = getattr(file, "filename", None)
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename.",
        )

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
            from backend.workers.tasks import execute_pdf_indexing_job
            staged_resp, job_id = BookIndexingPipeline.stage_upload_for_background_indexing(
                db=db,
                book_in=book_in,
                volume_number=resolved_volume_number,
                pdf_bytes=file_bytes,
                filename=filename,
                initiated_by_user_id=current_admin.id,
                explicit_book_id=book_id,
            )
            if background_tasks is not None and hasattr(background_tasks, "add_task"):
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
