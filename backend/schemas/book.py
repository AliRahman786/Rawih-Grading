from datetime import datetime
from typing import Any, Optional, List
from backend.schemas._compat import BaseModel, Field


class BookVolumeBase(BaseModel):
    volume_number: int = Field(..., ge=1)
    volume_title: Optional[str] = None
    total_pages: int = Field(default=0, ge=0)
    gcs_bucket_name: Optional[str] = None
    gcs_object_name: Optional[str] = None
    pdf_storage_path: Optional[str] = None
    original_filename: Optional[str] = None
    content_type: Optional[str] = "application/pdf"
    storage_backend: Optional[str] = None
    file_size_bytes: Optional[int] = None
    pdf_sha256: Optional[str] = None
    pdf_total_pages: int = Field(default=0, ge=0)
    pdf_processing_status: Optional[str] = None
    processing_status: str = "PENDING"
    uploaded_at: Optional[datetime] = None

    # Independent EPUB search engine storage metadata
    epub_gcs_bucket_name: Optional[str] = None
    epub_gcs_object_name: Optional[str] = None
    epub_storage_path: Optional[str] = None
    epub_original_filename: Optional[str] = None
    epub_content_type: Optional[str] = None
    epub_storage_backend: Optional[str] = None
    epub_file_size_bytes: Optional[int] = None
    epub_sha256: Optional[str] = None
    epub_total_pages: int = Field(default=0, ge=0)
    epub_chapters_count: int = Field(default=0, ge=0)
    epub_processing_status: Optional[str] = None
    epub_uploaded_at: Optional[datetime] = None


class BookVolumeRead(BookVolumeBase):
    id: str
    book_id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class BookPageBase(BaseModel):
    pdf_page_number: int = Field(..., ge=1)
    printed_page_number: Optional[int] = None
    chapter_title: Optional[str] = None
    page_text_arabic: str
    character_count: int = 0
    is_text_layer_valid: bool = True
    extraction_method: str = "TEXT_LAYER"
    ocr_confidence: int = 100
    needs_manual_review: bool = False


class BookPageRead(BookPageBase):
    id: str
    book_id: str
    volume_id: str
    created_at: Optional[datetime] = None


class BookBase(BaseModel):
    slug: Optional[str] = Field(default=None, max_length=128)
    title_arabic: str = Field(..., max_length=255)
    title_english: str = Field(..., max_length=255)
    author_arabic: str = Field(..., max_length=255)
    author_english: str = Field(..., max_length=255)
    author_death_year_hijri: Optional[int] = None
    death_year_hijri: Optional[int] = None
    edition: Optional[str] = None
    publisher: Optional[str] = None
    editor: Optional[str] = None
    publication_year: Optional[int] = None
    copyright_info: Optional[str] = None
    total_volumes: int = Field(default=1, ge=1)
    is_verified: bool = False
    verified_text_pdf: Optional[bool] = None
    processing_status: Optional[str] = None
    description: Optional[str] = None


class BookCreate(BookBase):
    id: Optional[str] = None


class BookRead(BookBase):
    id: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class BookDetailRead(BookRead):
    volumes: List[BookVolumeRead] = []

    def __init__(self, **data: Any):
        if "volumes" in data and data["volumes"] is not None:
            data["volumes"] = [
                v if isinstance(v, (dict, BookVolumeRead)) else BookVolumeRead.model_validate(v)
                for v in data["volumes"]
            ]
        super().__init__(**data)


class BookProcessingStatusResponse(BaseModel):
    book_id: str
    title_arabic: str
    title_english: str
    is_verified: bool
    processing_status: str
    total_volumes: int
    indexed_volumes_count: int = 0
    indexed_pages_count: int = 0
    latest_job_id: Optional[str] = None
    job_status: Optional[str] = None
    retry_count: int = 0
    ocr_pages_processed: int = 0
    pages_needing_manual_review: int = 0
    error_message: Optional[str] = None
    volumes: List[BookVolumeRead] = []

    def __init__(self, **data: Any):
        if "volumes" in data and data["volumes"] is not None:
            data["volumes"] = [
                v if isinstance(v, (dict, BookVolumeRead)) else BookVolumeRead.model_validate(v)
                for v in data["volumes"]
            ]
        super().__init__(**data)



