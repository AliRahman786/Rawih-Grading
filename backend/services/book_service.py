from typing import List, Optional
try:
    from sqlalchemy.orm import Session, joinedload
    from backend.models.book import Book
except ImportError:
    Session = None
    joinedload = lambda *args: None
    Book = None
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
        return db.query(Book).offset(skip).limit(limit).all()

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
        book_data = book_in.model_dump()
        book = Book(**book_data)
        db.add(book)
        db.commit()
        db.refresh(book)
        return book
