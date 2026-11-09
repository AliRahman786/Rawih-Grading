import re
import uuid
from typing import Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status
try:
    from fastapi import File, Form, UploadFile
except ImportError:
    File = Form = lambda *a, **kw: None
    UploadFile = object

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.book import Book, BookPage, BookVolume
except ImportError:
    Session = None
    get_db = lambda: None
    class _DummyModel:
        title_arabic = "title_arabic"
        slug = "slug"
        book_id = "book_id"
        volume_number = "volume_number"
        pdf_sha256 = "pdf_sha256"
        def __init__(self, **kw):
            for k, v in kw.items():
                setattr(self, k, v)
    Book = BookPage = BookVolume = _DummyModel

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.pdf_upload import (
    PdfUploadMetadata,
    PdfUploadResponse,
    PdfValidationReport,
)
from backend.schemas.user import UserProfileResponse
from backend.services.pdf_validator import PdfValidationService
from backend.services.storage_service import StorageService, sanitize_pdf_filename

router = APIRouter()

MAX_PDF_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB maximum PDF upload limit


def slugify(text: str) -> str:
    """
    Creates an URL/ID safe slug from Arabic or English book titles.
    """
    clean = re.sub(r"[^\w\s-]", "", text.lower()).strip()
    slug = re.sub(r"[-\s]+", "-", clean)
    return slug[:100] if slug else f"book-{uuid.uuid4().hex[:8]}"


def _validate_upload_security(file: UploadFile, content: bytes) -> str:
    """
    Enforces MIME type, filename sanitization, non-empty content, and maximum upload size limits.
    """
    if file.content_type not in ["application/pdf", "application/x-pdf", "application/octet-stream"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file content type '{file.content_type}'. Must be a valid PDF document."
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty."
        )
    if len(content) > MAX_PDF_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"PDF file exceeds maximum allowed size of {MAX_PDF_UPLOAD_BYTES // (1024 * 1024)} MB."
        )
    return sanitize_pdf_filename(getattr(file, "filename", None))


@router.post(
    "/validate",
    response_model=PdfValidationReport,
    summary="Validate Arabic PDF Without Saving (Admin Only)",
    description="Inspects an uploaded PDF, checking Arabic text density, encoding issues, and page quality without persisting records."
)
async def validate_pdf_dry_run(
    file: UploadFile = File(..., description="Text-based Arabic Islamic reference PDF"),
    current_admin: UserProfileResponse = Depends(require_admin)
):
    """
    Validates an uploaded PDF and returns the complete quality and diagnostics report.
    Status can be ACCEPTED, PARTIALLY_ACCEPTED, or REJECTED.
    """
    content = await file.read()
    safe_filename = _validate_upload_security(file, content)
    report, _ = PdfValidationService.validate_and_extract(content, filename=safe_filename)
    return report


@router.post(
    "/upload",
    response_model=PdfUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Administrator PDF Upload and Ingestion",
    description="Uploads a text-based Arabic PDF with full academic metadata. Rejects image-only/corrupt files."
)
async def upload_and_process_pdf(
    # Metadata fields
    title_arabic: str = Form(..., description="Arabic book title (e.g. تهذيب الكمال)"),
    title_english: str = Form(..., description="Transliterated English title"),
    author_arabic: str = Form(..., description="Author in Arabic"),
    author_english: str = Form(..., description="Author in English"),
    author_death_year_hijri: Optional[int] = Form(None),
    publisher: Optional[str] = Form(None),
    editor: Optional[str] = Form(None, description="Tahqiq / Muhaqqiq"),
    edition: Optional[str] = Form(None),
    publication_year: Optional[int] = Form(None),
    number_of_volumes: int = Form(1, ge=1),
    volume_number: int = Form(1, ge=1),
    copyright_info: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    # PDF File
    file: UploadFile = File(...),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Uploads a classical Islamic PDF volume, stores the raw PDF via StorageService (GCS or local adapter),
    extracts text page-by-page, and indexes pages into PostgreSQL.
    Rejects PDFs with status 'REJECTED' with 422 Unprocessable Entity.
    """
    pdf_bytes = await file.read()
    safe_filename = _validate_upload_security(file, pdf_bytes)

    # 2. Extract and validate
    report, _ = PdfValidationService.validate_and_extract(
        pdf_bytes, filename=safe_filename
    )

    # 3. Reject invalid/image-only PDFs
    if report.status == "REJECTED":
        reasons_joined = "; ".join(report.rejection_reasons)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "message": f"PDF upload rejected: {reasons_joined}",
                "report": report.model_dump()
            }
        )

    # 4. Resolve or create Book entity
    generated_slug = f"{slugify(title_english)}-{author_death_year_hijri or 'ref'}"
    book = db.query(Book).filter(
        (Book.title_arabic == title_arabic) | (Book.slug == generated_slug)
    ).first()

    if not book:
        book = Book(
            id=str(uuid.uuid4()),
            slug=generated_slug,
            title_arabic=title_arabic,
            title_english=title_english,
            author_arabic=author_arabic,
            author_english=author_english,
            author_death_year_hijri=author_death_year_hijri,
            edition=edition,
            publisher=publisher,
            editor=editor,
            publication_year=publication_year,
            copyright_info=copyright_info,
            total_volumes=number_of_volumes,
            is_verified=(report.status == "ACCEPTED"),
            description=description,
        )
        db.add(book)
        db.flush()
    else:
        if editor and not book.editor:
            book.editor = editor
        if publisher and not book.publisher:
            book.publisher = publisher
        if not book.is_verified and report.status == "ACCEPTED":
            book.is_verified = True

    # 5. Check if this volume number or exact PDF SHA-256 hash already exists
    existing_vol = db.query(BookVolume).filter(
        BookVolume.book_id == book.id,
        BookVolume.volume_number == volume_number
    ).first()

    if existing_vol:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Volume {volume_number} for book '{book.title_english}' has already been indexed."
        )

    duplicate_hash_vol = db.query(BookVolume).filter(
        BookVolume.pdf_sha256 == report.sha256_hash
    ).first()

    if duplicate_hash_vol and getattr(duplicate_hash_vol, "pdf_sha256", None) == report.sha256_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate PDF detected: File with SHA-256 '{report.sha256_hash}' is already indexed."
        )

    # 6. Upload raw PDF to Google Cloud Storage (or local storage adapter)
    stored_meta = StorageService.upload_pdf_volume(
        book_id=book.id,
        volume_number=volume_number,
        pdf_bytes=pdf_bytes,
        original_filename=safe_filename,
        processing_status="STORED",
    )

    # 7. Create BookVolume record
    volume = BookVolume(
        id=str(uuid.uuid4()),
        book_id=book.id,
        volume_number=volume_number,
        volume_title=f"Volume {volume_number}",
        total_pages=report.total_pages,
        pdf_storage_path=stored_meta.storage_uri,
        file_size_bytes=report.file_size_bytes,
        pdf_sha256=report.sha256_hash,
    )
    db.add(volume)
    db.commit()
    db.refresh(volume)

    # 8. Execute BookIndexingPipeline (stores searchable text, quality score, and IndexJob tracking)
    from backend.services.indexing_pipeline import BookIndexingPipeline
    job = BookIndexingPipeline.index_book_volume(
        db=db,
        book_id=book.id,
        volume_id=volume.id,
        pdf_bytes=pdf_bytes,
    )
    StorageService.update_processing_status(book.id, volume_number, "INDEXED")

    db.refresh(book)
    db.refresh(volume)

    status_message = (
        f"PDF successfully verified, stored ({stored_meta.storage_backend}), and indexed ({report.status}). "
        f"{job.pages_processed} pages stored with normalized searchable text and quality tracking."
    )

    return PdfUploadResponse(
        book=book,
        volume=volume,
        validation_report=report,
        pages_saved=job.pages_processed,
        message=status_message
    )
