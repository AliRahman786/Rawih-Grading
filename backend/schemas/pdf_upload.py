from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, Field
except ImportError:
    # Minimal fallback for environments running pure python standard library tests
    from dataclasses import dataclass, field

    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self):
            return self.__dict__

    def Field(default=None, **kwargs):
        return default

from backend.schemas.book import BookRead, BookVolumeRead


class PageValidationResult(BaseModel):
    """
    Detailed extraction and quality analysis for a single PDF page.
    """
    pdf_page_number: int = Field(..., ge=1, description="1-based physical page index in the PDF")
    printed_page_number: Optional[int] = Field(None, description="Manuscript/printed page number if detected")
    character_count: int = Field(..., ge=0, description="Total characters extracted")
    arabic_character_count: int = Field(..., ge=0, description="Arabic Unicode characters count")
    arabic_ratio: float = Field(..., ge=0.0, le=1.0, description="Proportion of Arabic characters")
    is_empty: bool = Field(..., description="True if no characters extracted")
    has_suspicious_encoding: bool = Field(..., description="True if replacement chars (U+FFFD), broken nulls, or mojibake detected")
    quality_score: float = Field(..., ge=0.0, le=1.0, description="Per-page extraction quality score (0.0 to 1.0)")
    sample_text: str = Field(..., description="Brief snippet of extracted text for auditing")
    issues: List[str] = Field(default_factory=list, description="Specific diagnostics for this page")


class PdfValidationReport(BaseModel):
    """
    Comprehensive verification report generated upon PDF validation.
    """
    status: str = Field(..., description="'ACCEPTED', 'PARTIALLY_ACCEPTED', or 'REJECTED'")
    total_pages: int = Field(..., ge=0)
    pages_with_usable_text: int = Field(..., ge=0)
    pages_empty: int = Field(..., ge=0)
    pages_with_encoding_issues: int = Field(..., ge=0)
    overall_quality_score: float = Field(..., ge=0.0, le=1.0)
    overall_arabic_ratio: float = Field(..., ge=0.0, le=1.0)
    total_characters_extracted: int = Field(..., ge=0)
    total_arabic_characters: int = Field(..., ge=0)
    file_size_bytes: int = Field(..., ge=0)
    sha256_hash: str
    rejection_reasons: List[str] = Field(default_factory=list)
    warning_messages: List[str] = Field(default_factory=list)
    page_details: List[PageValidationResult] = Field(default_factory=list)


class PdfUploadMetadata(BaseModel):
    """
    Admin metadata provided during PDF upload.
    """
    title_arabic: str = Field(..., min_length=2, max_length=255)
    title_english: str = Field(..., min_length=2, max_length=255)
    author_arabic: str = Field(..., min_length=2, max_length=255)
    author_english: str = Field(..., min_length=2, max_length=255)
    author_death_year_hijri: Optional[int] = None
    publisher: Optional[str] = Field(None, max_length=255)
    editor: Optional[str] = Field(None, max_length=255, description="Tahqiq / Editor name")
    edition: Optional[str] = Field(None, max_length=128)
    publication_year: Optional[int] = None
    number_of_volumes: int = Field(default=1, ge=1)
    volume_number: int = Field(default=1, ge=1)
    copyright_info: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None


class PdfUploadResponse(BaseModel):
    """
    Response returned to administrator after upload and validation.
    """
    book_id: Optional[str] = None
    processing_status: str = "READY"
    book: BookRead
    volume: BookVolumeRead
    validation_report: PdfValidationReport
    pages_saved: int
    message: str

