from datetime import datetime
from typing import Any, List, Optional
from backend.schemas._compat import BaseModel, Field


class EpubMetadataRead(BaseModel):
    title: Optional[str] = None
    creator: Optional[str] = None
    language: Optional[str] = "ar"
    identifier: Optional[str] = None
    publisher: Optional[str] = None
    date: Optional[str] = None


class EpubPageRead(BaseModel):
    page_index: int
    printed_page_number: Optional[int] = None
    chapter_title: Optional[str] = None
    text_arabic: str
    character_count: int
    searchable_text: Optional[str] = None


class EpubValidationReport(BaseModel):
    status: str = Field(..., description="'ACCEPTED' or 'REJECTED'")
    total_pages: int = 0
    chapters_detected: List[str] = []
    total_arabic_characters: int = 0
    overall_arabic_ratio: float = 0.0
    metadata: EpubMetadataRead = Field(default_factory=EpubMetadataRead)
    rejection_reasons: List[str] = []


class EpubUploadResponse(BaseModel):
    book_id: str
    volume_id: str
    volume_number: int = 1
    title_arabic: str
    title_english: str
    author_arabic: str
    author_english: str
    total_pages_indexed: int
    chapters_indexed: int
    entries_indexed: int = 0
    sample_headings: List[str] = []
    narrators_matched: int = 0
    statements_extracted: int = 0
    citations_recorded: int = 0
    epub_storage_uri: Optional[str] = None
    epub_gcs_bucket_name: Optional[str] = None
    epub_gcs_object_name: Optional[str] = None
    epub_sha256: Optional[str] = None
    epub_file_size_bytes: Optional[int] = None
    epub_original_filename: Optional[str] = None
    storage_backend: Optional[str] = None
    status: str = "INDEXED"
    message: str = ""
    indexed_at: Optional[datetime] = None


class CitationConnectionResponse(BaseModel):
    book_id: str
    book_title_arabic: str = ""
    book_title_english: str = ""
    volume_number: int
    printed_page_number: Optional[int] = None
    chapter_title: Optional[str] = None
    pdf_page_number: Optional[int] = None
    mapping_status: str = Field(
        default="VERIFIED",
        description="'VERIFIED', 'UNCERTAIN_MAPPING', or 'NO_PDF_AVAILABLE'"
    )
    is_verified: bool = False
    is_uncertain: bool = False
    pdf_url: Optional[str] = None
    warning: Optional[str] = None
    message: str = ""


class CustomerLibraryBookVolume(BaseModel):
    volume_number: int
    volume_title: Optional[str] = None
    total_pages: int = 0
    file_size_bytes: Optional[int] = None
    pdf_sha256: Optional[str] = None
    original_filename: Optional[str] = None
    gcs_object_name: Optional[str] = None
    pdf_url: Optional[str] = None
    has_pdf: bool = True


class CustomerLibraryBook(BaseModel):
    book_id: str
    title_arabic: str
    title_english: str
    author_arabic: str
    author_english: str
    death_year_hijri: Optional[int] = None
    description: Optional[str] = None
    total_volumes: int = 1
    available_volumes: List[CustomerLibraryBookVolume] = []
    has_pdf_copies: bool = True
