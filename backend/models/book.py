import uuid
from sqlalchemy import Column, String, Integer, Boolean, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel


class Book(TimeStampedModel):
    """
    2. books:
    Primary registry for Islamic reference books (e.g., Tahdhib al-Kamal, Tahdhib al-Tahdhib, Al-Jarh wa al-Ta'dil).
    Stores metadata regarding authorship, Hijri death date, total volumes, and indexing verification status.
    """
    __tablename__ = "books"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    slug = Column(String(128), unique=True, index=True, nullable=False)
    title_arabic = Column(String(255), nullable=False, index=True)
    title_english = Column(String(255), nullable=False, index=True)
    author_arabic = Column(String(255), nullable=False, index=True)
    author_english = Column(String(255), nullable=False, index=True)
    author_death_year_hijri = Column(Integer, nullable=True, index=True)
    edition = Column(String(128), nullable=True)
    publisher = Column(String(255), nullable=True)
    editor = Column(String(255), nullable=True)  # Muhaqqiq / Editor
    publication_year = Column(Integer, nullable=True)  # Publication year (Gregorian or Hijri)
    copyright_info = Column(String(255), nullable=True)  # Public domain / academic reference notice
    total_volumes = Column(Integer, default=1, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)  # Verified text extraction
    description = Column(Text, nullable=True)

    # Relationships
    volumes = relationship("BookVolume", back_populates="book", cascade="all, delete-orphan", order_by="BookVolume.volume_number")
    pages = relationship("BookPage", back_populates="book", cascade="all, delete-orphan")
    citations = relationship("Citation", back_populates="book")
    index_jobs = relationship("IndexJob", back_populates="book")

    def __init__(self, **kwargs):
        kwargs.setdefault("total_volumes", 1)
        kwargs.setdefault("is_verified", False)
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return f"<Book id={self.id} title={self.title_english} volumes={self.total_volumes}>"


class BookVolume(TimeStampedModel):
    """
    3. book_volumes:
    Represents an individual canonical volume of a multi-volume work.
    Maintains independent storage metadata for:
    - Customer Library PDF copies (digital-library/ prefix in GCS)
    - Search Engine EPUB files (search-data/ prefix in GCS)
    Never overwrites EPUB metadata during PDF uploads or PDF metadata during EPUB uploads.
    """
    __tablename__ = "book_volumes"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    book_id = Column(String(36), ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True)
    volume_number = Column(Integer, nullable=False)
    volume_title = Column(String(255), nullable=True)
    total_pages = Column(Integer, default=0, nullable=False)

    # Independent Customer Library PDF storage metadata
    gcs_bucket_name = Column(String(255), nullable=True)
    gcs_object_name = Column(String(512), nullable=True)
    pdf_storage_path = Column(String(512), nullable=True)  # Cloud storage URI (e.g., gs://<bucket>/digital-library/...)
    original_filename = Column(String(255), nullable=True)
    content_type = Column(String(128), default="application/pdf", nullable=True)
    storage_backend = Column(String(64), default="google_cloud_storage", nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    pdf_sha256 = Column(String(64), nullable=True, index=True)
    pdf_total_pages = Column(Integer, default=0, nullable=False)
    pdf_processing_status = Column(String(32), nullable=True, index=True)
    processing_status = Column(String(32), default="PENDING", nullable=False, index=True)
    uploaded_at = Column(DateTime(timezone=True), nullable=True)

    # Independent Search Engine EPUB storage metadata
    epub_gcs_bucket_name = Column(String(255), nullable=True)
    epub_gcs_object_name = Column(String(512), nullable=True)
    epub_storage_path = Column(String(512), nullable=True)  # Cloud storage URI (e.g., gs://<bucket>/search-data/...)
    epub_original_filename = Column(String(255), nullable=True)
    epub_content_type = Column(String(128), nullable=True)
    epub_storage_backend = Column(String(64), nullable=True)
    epub_file_size_bytes = Column(Integer, nullable=True)
    epub_sha256 = Column(String(64), nullable=True, index=True)
    epub_total_pages = Column(Integer, default=0, nullable=False)
    epub_chapters_count = Column(Integer, default=0, nullable=False)
    epub_processing_status = Column(String(32), nullable=True, index=True)
    epub_uploaded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("book_id", "volume_number", name="uq_book_volume_number"),
    )

    # Relationships
    book = relationship("Book", back_populates="volumes")
    pages = relationship("BookPage", back_populates="volume", cascade="all, delete-orphan", order_by="BookPage.pdf_page_number")
    citations = relationship("Citation", back_populates="volume")

    def __init__(self, **kwargs):
        kwargs.setdefault("total_pages", 0)
        kwargs.setdefault("pdf_total_pages", 0)
        kwargs.setdefault("epub_total_pages", 0)
        kwargs.setdefault("epub_chapters_count", 0)
        kwargs.setdefault("content_type", "application/pdf")
        kwargs.setdefault("storage_backend", "google_cloud_storage")
        kwargs.setdefault("processing_status", "PENDING")
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return (
            f"<BookVolume id={self.id} book_id={self.book_id} vol={self.volume_number} "
            f"status={self.processing_status} epub_status={self.epub_processing_status} pdf_status={self.pdf_processing_status}>"
        )


class BookPage(TimeStampedModel):
    """
    4. book_pages:
    Stores extracted Arabic text on a page-by-page basis from EPUB (or legacy verified text layers).
    Preserves chapter headings, exact printed manuscript page numbers, and searchable normalized Arabic text.
    """
    __tablename__ = "book_pages"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    book_id = Column(String(36), ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True)
    volume_id = Column(String(36), ForeignKey("book_volumes.id", ondelete="CASCADE"), nullable=False, index=True)
    pdf_page_number = Column(Integer, nullable=False, index=True)  # 1-based page/segment index
    printed_page_number = Column(Integer, nullable=True, index=True)  # Printed page header on physical book
    chapter_title = Column(String(255), nullable=True)  # Chapter heading extracted from EPUB
    page_text_arabic = Column(Text, nullable=False)  # Clean extracted Arabic text layer
    searchable_text = Column(Text, nullable=True)  # Normalized Arabic text (tashkeel/harakat stripped, normalized alef/ya)
    character_count = Column(Integer, default=0, nullable=False)
    quality_score = Column(Integer, default=100, nullable=False)  # Quality score percentage (0-100)
    is_text_layer_valid = Column(Boolean, default=True, nullable=False)  # False if unreadable scan / blank
    extraction_method = Column(String(32), default="TEXT_LAYER", nullable=False)  # EPUB, TEXT_LAYER, OCR, MIXED_TEXT_AND_OCR, MANUAL_REVIEW_REQUIRED
    ocr_confidence = Column(Integer, default=100, nullable=False)  # Confidence score percentage (0-100)
    needs_manual_review = Column(Boolean, default=False, nullable=False, index=True)  # True if unreadable or low OCR confidence

    __table_args__ = (
        UniqueConstraint("volume_id", "pdf_page_number", name="uq_volume_pdf_page"),
    )

    # Relationships
    book = relationship("Book", back_populates="pages")
    volume = relationship("BookVolume", back_populates="pages")
    citations = relationship("Citation", back_populates="page")

    def __init__(self, **kwargs):
        kwargs.setdefault("character_count", 0)
        kwargs.setdefault("quality_score", 100)
        kwargs.setdefault("is_text_layer_valid", True)
        kwargs.setdefault("extraction_method", "TEXT_LAYER")
        kwargs.setdefault("ocr_confidence", 100)
        kwargs.setdefault("needs_manual_review", False)
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return (
            f"<BookPage id={self.id} volume_id={self.volume_id} "
            f"pdf_pg={self.pdf_page_number} printed_pg={self.printed_page_number} "
            f"method={self.extraction_method} review={self.needs_manual_review}>"
        )


