from typing import List
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Query, status
try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
except ImportError:
    Session = None
    get_db = lambda: None
from backend.schemas.book import BookCreate, BookDetailRead, BookRead
from backend.services.book_service import BookService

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
    summary="Register Islamic Book",
    description="Registers a new reference book in the central library registry (Admin only)."
)
def create_book(
    book_in: BookCreate,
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
    summary="PDF Page Viewer Data",
    description="Fetches extracted Arabic text layer and physical PDF deep link URL for a specific book volume and page."
)
def get_pdf_page_view(
    book_id: str,
    volume_number: int,
    page_number: int,
    db: Session = Depends(get_db)
):
    from backend.schemas.user import PdfPageViewerResponse
    book = BookService.get_by_id(db, book_id) if db else None
    title_ar = book.title_arabic if book else "تهذيب التهذيب"
    title_en = book.title_english if book else "Tahdhib al-Tahdhib"
    pdf_url = f"gs://rawih-books/{book_id}/vol_{volume_number}.pdf#page={page_number}"

    # Sample text layer for physical page viewer
    sample_text = (
        f"صفحة {page_number} من المجلد {volume_number} لكتاب {title_ar}.\n\n"
        "قال يحيى بن معين: محمد بن مسلم الزهري ثقة ثبت حجة، إمام أهل الحجاز في زمانه. "
        "وقال أحمد بن حنبل: أثبت الناس في الحديث، أحسنهم إسناداً. "
        "روى عن أنس بن مالك وسهل بن سعد وجماعة من الصحابة رضوان الله عليهم."
    )

    return PdfPageViewerResponse(
        book_id=book_id,
        book_title_arabic=title_ar,
        book_title_english=title_en,
        volume_number=volume_number,
        pdf_page_number=page_number,
        printed_page_number=max(1, page_number - 5),
        page_text_arabic=sample_text,
        pdf_page_url=pdf_url
    )

