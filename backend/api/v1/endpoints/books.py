from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Query, status
try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.book import Book, BookPage, BookVolume
except ImportError:
    Session = None
    get_db = lambda: None
    class Book:  # type: ignore
        id = "id"
    class BookVolume:  # type: ignore
        id = "id"
        book_id = "book_id"
        volume_number = "volume_number"
    class BookPage:  # type: ignore
        id = "id"
        book_id = "book_id"
        volume_id = "volume_id"
        pdf_page_number = "pdf_page_number"

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.book import (
    BookCreate,
    BookDetailRead,
    BookProcessingStatusResponse,
    BookRead,
)
from backend.schemas.epub import (
    CitationConnectionResponse,
    CustomerLibraryBook,
    CustomerLibraryBookVolume,
)
from backend.schemas.user import PdfPageViewerResponse, UserProfileResponse
from backend.services.book_service import BookService
from backend.services.citation_connection_service import CitationConnectionService
from backend.services.storage_service import StorageService

router = APIRouter()


def _compute_book_processing_status(book: Book, volumes: list) -> str:
    if not volumes:
        return "READY" if getattr(book, "is_verified", False) else "PENDING"
    statuses = [str(getattr(v, "processing_status", "") or "").upper() for v in volumes]
    if any(s == "FAILED" for s in statuses):
        return "FAILED"
    if any(s == "PROCESSING" for s in statuses):
        return "PROCESSING"
    if any(s == "PARTIALLY_ACCEPTED" for s in statuses):
        return "PARTIALLY_ACCEPTED"
    if all(s in ("READY", "ACCEPTED", "INDEXED") for s in statuses):
        return "READY"
    return statuses[-1] or ("READY" if getattr(book, "is_verified", False) else "PENDING")


@router.get(
    "",
    response_model=List[BookRead],
    summary="List Canonical Islamic Books",
    description="Retrieve all verified classical reference books indexed in the central library."
)
def list_books(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db)
):
    books = BookService.get_all(db, skip=skip, limit=limit)
    for b in books:
        vols = getattr(b, "volumes", None) or []
        if not getattr(b, "processing_status", None):
            setattr(b, "processing_status", _compute_book_processing_status(b, vols))
    return books


@router.get(
    "/{book_id}",
    response_model=BookDetailRead,
    summary="Get Book Metadata",
    description="Retrieve details for a specific canonical Islamic reference work, including volumes."
)
def get_book(
    book_id: str,
    db: Session = Depends(get_db)
):
    book = BookService.get_by_id(db, book_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Islamic reference work with ID '{book_id}' not found"
        )
    vols = getattr(book, "volumes", None) or []
    if not getattr(book, "processing_status", None):
        setattr(book, "processing_status", _compute_book_processing_status(book, vols))
    return book


@router.get(
    "/{book_id}/status",
    response_model=BookProcessingStatusResponse,
    summary="Get Book & Volume PDF Processing Status",
    description="Retrieves real-time PostgreSQL processing status, background job status, OCR metrics, volume storage metadata, and indexed page counts for a book."
)
def get_book_processing_status(
    book_id: str,
    db: Session = Depends(get_db)
):
    if db is None or not hasattr(db, "query"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is required to inspect book processing status."
        )
    book = BookService.get_by_id(db, book_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Islamic reference work with ID '{book_id}' not found"
        )
    volumes = getattr(book, "volumes", None) or db.query(BookVolume).filter(BookVolume.book_id == book_id).all()
    volumes = [v for v in volumes if getattr(v, "book_id", book_id) == book_id]
    pages_count = sum(int(getattr(v, "total_pages", 0) or 0) for v in volumes)
    indexed_vols_count = sum(
        1 for v in volumes
        if str(getattr(v, "processing_status", "") or "").upper() in ("READY", "ACCEPTED", "INDEXED", "NEEDS_MANUAL_REVIEW")
    )
    overall_status = _compute_book_processing_status(book, volumes)

    latest_job_id = None
    job_status = None
    retry_count = 0
    ocr_pages_processed = 0
    pages_needing_manual_review = 0
    error_message = None

    try:
        from backend.models.index_job import IndexJob
        jobs = (
            db.query(IndexJob)
            .filter(IndexJob.book_id == book_id)
            .order_by(IndexJob.created_at.desc())
            .all()
        )
        jobs = [j for j in jobs if getattr(j, "book_id", book_id) == book_id]
        if jobs:
            latest_job = jobs[0]
            latest_job_id = getattr(latest_job, "id", None)
            job_status = getattr(latest_job, "status", None)
            retry_count = int(getattr(latest_job, "retry_count", 0) or 0)
            ocr_pages_processed = int(getattr(latest_job, "ocr_pages_processed", 0) or 0)
            pages_needing_manual_review = int(getattr(latest_job, "pages_needing_manual_review", 0) or 0)
            error_message = getattr(latest_job, "error_log", None)
    except Exception:
        pass

    return BookProcessingStatusResponse(
        book_id=book.id,
        title_arabic=book.title_arabic,
        title_english=book.title_english,
        is_verified=bool(getattr(book, "is_verified", False)),
        processing_status=overall_status,
        total_volumes=int(getattr(book, "total_volumes", len(volumes) or 1)),
        indexed_volumes_count=indexed_vols_count,
        indexed_pages_count=pages_count,
        latest_job_id=latest_job_id,
        job_status=job_status,
        retry_count=retry_count,
        ocr_pages_processed=ocr_pages_processed,
        pages_needing_manual_review=pages_needing_manual_review,
        error_message=error_message,
        volumes=volumes,
    )



@router.post(
    "",
    response_model=BookRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register Islamic Book (Admin Only)",
    description="Registers a new reference book in the central library registry (Admin only)."
)
def create_book(
    book_in: BookCreate,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    if book_in.id:
        existing = BookService.get_by_id(db, book_in.id)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Book with ID '{book_in.id}' already exists"
            )
    return BookService.create(db, book_in)


@router.get(
    "/{book_id}/volumes/{volume_number}/pages/{page_number}",
    response_model=PdfPageViewerResponse,
    summary="PDF Page Viewer Data",
    description="Fetches verified extracted Arabic text layer and physical PDF deep link URL for an indexed book volume and page."
)
def get_pdf_page_view(
    book_id: str,
    volume_number: int,
    page_number: int,
    db: Optional[Session] = Depends(get_db)
):
    """
    Retrieves the real indexed BookPage and BookVolume records from PostgreSQL.
    Never invents or fabricates sample Arabic passages or printed page numbers.
    """
    if db is None or not hasattr(db, "query"):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database session is required to retrieve verified book pages."
        )

    book = BookService.get_by_id(db, book_id)
    if not book:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Book '{book_id}' does not exist in the verified library."
        )

    volumes = db.query(BookVolume).filter(
        BookVolume.book_id == book_id,
        BookVolume.volume_number == volume_number
    ).all()
    volume = next(
        (v for v in volumes if getattr(v, "book_id", book_id) == book_id and getattr(v, "volume_number", volume_number) == volume_number),
        None
    )
    if not volume:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Volume {volume_number} for book '{book_id}' is not indexed."
        )

    pages = db.query(BookPage).filter(
        BookPage.volume_id == volume.id,
        BookPage.pdf_page_number == page_number
    ).all()
    page = next(
        (
            p for p in pages
            if getattr(p, "volume_id", volume.id) == volume.id
            and getattr(p, "pdf_page_number", None) == page_number
        ),
        None
    )
    if not page:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"PDF page {page_number} in Volume {volume_number} of book '{book_id}' does not exist."
        )

    pdf_url = StorageService.get_page_deep_link(
        book_id=book_id,
        volume_number=volume_number,
        pdf_page_number=page_number,
        pdf_storage_path=getattr(volume, "pdf_storage_path", None),
        db=db,
        volume=volume
    )

    return PdfPageViewerResponse(
        book_id=book_id,
        book_title_arabic=book.title_arabic,
        book_title_english=book.title_english,
        volume_number=volume_number,
        pdf_page_number=page.pdf_page_number,
        printed_page_number=getattr(page, "printed_page_number", None),
        page_text_arabic=page.page_text_arabic,
        pdf_page_url=pdf_url
    )


@router.get(
    "/{book_id}/volumes/{volume_number}/stream.pdf",
    summary="Stream Stored Volume PDF",
    description="Streams the verified PDF byte stream from Google Cloud Storage or local storage using durable PostgreSQL metadata."
)
def stream_pdf_volume(
    book_id: str,
    volume_number: int,
    db: Optional[Session] = Depends(get_db)
):
    try:
        pdf_bytes = StorageService.read_pdf_bytes(book_id=book_id, volume_number=volume_number, db=db)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc)
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Unable to stream PDF volume from storage backend: {exc}"
        )

    try:
        from fastapi.responses import Response
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="{book_id}_vol_{volume_number}.pdf"'
            }
        )
    except ImportError:
        return pdf_bytes


@router.get(
    "/library/customer",
    response_model=List[CustomerLibraryBook],
    summary="List Customer Digital Reading Library Books (PDF Only)",
    description=(
        "Image-Based PDF – Customer Library Only: Retrieves books available in the customer "
        "digital reading library. PDFs are used exclusively for reading original manuscript pages, "
        "completely separated from the EPUB search and indexing engine."
    )
)
def list_customer_library_books(
    db: Session = Depends(get_db)
):
    books = db.query(Book).all() if hasattr(db, "query") else []
    result: List[CustomerLibraryBook] = []

    for b in books:
        vols = db.query(BookVolume).filter(BookVolume.book_id == b.id).order_by(BookVolume.volume_number).all()
        # Filter for volumes that have a PDF reading copy
        pdf_vols: List[CustomerLibraryBookVolume] = []
        for v in vols:
            has_pdf = bool(getattr(v, "pdf_storage_path", None) or getattr(v, "gcs_object_name", None))
            deep_link = None
            if has_pdf:
                deep_link = StorageService.get_page_deep_link(
                    book_id=b.id,
                    volume_number=v.volume_number,
                    pdf_page_number=1,
                    pdf_storage_path=getattr(v, "pdf_storage_path", None),
                    db=db,
                    volume=v,
                )
            pdf_vols.append(
                CustomerLibraryBookVolume(
                    volume_number=v.volume_number,
                    volume_title=getattr(v, "volume_title", None) or f"Volume {v.volume_number}",
                    total_pages=int(getattr(v, "total_pages", 0) or 0),
                    file_size_bytes=getattr(v, "file_size_bytes", None),
                    pdf_url=deep_link,
                    has_pdf=has_pdf,
                )
            )

        result.append(
            CustomerLibraryBook(
                book_id=b.id,
                title_arabic=b.title_arabic,
                title_english=b.title_english,
                author_arabic=b.author_arabic,
                author_english=b.author_english,
                death_year_hijri=getattr(b, "author_death_year_hijri", None),
                description=getattr(b, "description", None),
                total_volumes=int(getattr(b, "total_volumes", len(pdf_vols) or 1)),
                available_volumes=pdf_vols,
                has_pdf_copies=any(pv.has_pdf for pv in pdf_vols),
            )
        )

    return result


@router.get(
    "/{book_id}/volumes/{volume_number}/resolve-citation",
    response_model=CitationConnectionResponse,
    summary="Resolve EPUB Citation to Original Physical PDF Page (With Uncertainty Detection)",
    description=(
        "Citation Connection: Uses EPUB references (book, volume, chapter, and printed page number) "
        "to identify the corresponding PDF page in the Customer Library. Distinguishes printed page numbers "
        "from PDF page indexes, flags uncertain page mappings instead of guessing, and never fabricates coordinates."
    )
)
def resolve_epub_citation_to_pdf(
    book_id: str,
    volume_number: int,
    printed_page: Optional[int] = Query(None, description="Printed physical page number from EPUB"),
    chapter: Optional[str] = Query(None, description="Optional chapter heading from EPUB"),
    db: Session = Depends(get_db),
):
    return CitationConnectionService.resolve_pdf_page_connection(
        db=db,
        book_id=book_id,
        volume_number=volume_number,
        printed_page_number=printed_page,
        chapter_title=chapter,
    )

