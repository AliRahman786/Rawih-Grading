from typing import List, Optional
try:
    from sqlalchemy.orm import Session, joinedload
    from backend.models.book import Book
except ImportError:
    Session = None
    joinedload = lambda *args, **kwargs: None
    class Book:  # type: ignore
        id = "id"
        volumes = "volumes"
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

from backend.schemas.book import BookCreate


class BookService:
    @staticmethod
    def get_all(
        db: Session,
        skip: int = 0,
        limit: int = 50
    ) -> List[Book]:
        """
        Retrieves all indexed classical Islamic reference works.
        """
        return (
            db.query(Book)
            .options(joinedload(Book.volumes))
            .offset(skip)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get_by_id(db: Session, book_id: str) -> Optional[Book]:
        """
        Fetches an indexed book by its primary key ID including volume metadata.
        """
        return (
            db.query(Book)
            .options(joinedload(Book.volumes))
            .filter(Book.id == book_id)
            .first()
        )

    @staticmethod
    def create(db: Session, book_in: BookCreate) -> Book:
        """
        Registers an Islamic reference work in the central library.
        """
        import re
        import uuid
        book_data = dict(book_in.model_dump())
        death_yr = book_data.pop("death_year_hijri", None)
        if book_data.get("author_death_year_hijri") is None and death_yr is not None:
            book_data["author_death_year_hijri"] = death_yr
        verified_pdf = book_data.pop("verified_text_pdf", None)
        if verified_pdf is not None and not book_data.get("is_verified"):
            book_data["is_verified"] = bool(verified_pdf)
        book_data.pop("processing_status", None)
        if not book_data.get("slug"):
            base_slug = re.sub(r"[^\w\s-]", "", (book_data.get("title_english") or book_data.get("id") or "book").lower()).strip()
            base_slug = re.sub(r"[-\s]+", "-", base_slug)[:100]
            book_data["slug"] = base_slug or f"book-{uuid.uuid4().hex[:8]}"
        if not book_data.get("id"):
            book_data.pop("id", None)
        book = Book(**book_data)
        db.add(book)
        db.commit()
        db.refresh(book)
        return book

