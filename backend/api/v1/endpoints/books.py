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
from backend.schemas.book import BookCreate, BookDetailRead, BookRead
from backend.schemas.user import PdfPageViewerResponse, UserProfileResponse
from backend.services.book_service import BookService
from backend.services.storage_service import StorageService

router = APIRouter()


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
    return BookService.get_all(db, skip=skip, limit=limit)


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
    return book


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
        pdf_storage_path=getattr(volume, "pdf_storage_path", None)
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
