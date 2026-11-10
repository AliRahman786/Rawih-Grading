from typing import Any, List, Optional
from backend.schemas._compat import BaseModel, ConfigDict, Field
from backend.schemas.book import BookRead, BookVolumeRead


class PageValidationResult(BaseModel):
    """
    Detailed extraction and quality analysis for a single PDF page.
    """
    pdf_page_number: int = Field(..., ge=1, description="1-based physical page index in the PDF")
    printed_page_number: Optional[int] = Field(None, description="Manuscript/printed page number if detected")
    character_count: int = Field(0, ge=0, description="Total characters extracted")
    arabic_character_count: int = Field(0, ge=0, description="Arabic Unicode characters count")
    arabic_char_count: int = Field(0, ge=0, description="Alias for Arabic Unicode characters count")
    arabic_ratio: float = Field(0.0, ge=0.0, le=1.0, description="Proportion of Arabic characters")
    is_empty: bool = Field(False, description="True if no characters extracted")
    is_usable: bool = Field(True, description="True if page contains usable Arabic text")
    has_suspicious_encoding: bool = Field(False, description="True if replacement chars (U+FFFD), broken nulls, or mojibake detected")
    quality_score: float = Field(1.0, ge=0.0, le=1.0, description="Per-page extraction quality score (0.0 to 1.0)")
    sample_text: str = Field("", description="Brief snippet of extracted text for auditing")
    issues: List[str] = Field(default_factory=list, description="Specific diagnostics for this page")
    extraction_method: str = "TEXT_LAYER"  # TEXT_LAYER, OCR, MIXED_TEXT_AND_OCR, MANUAL_REVIEW_REQUIRED
    ocr_confidence: float = 1.0
    needs_manual_review: bool = False
    rejection_reason: Optional[str] = None


PageQualityReport = PageValidationResult


class PdfValidationReport(BaseModel):
    """
    Comprehensive verification report generated upon PDF validation.
    """
    status: str = Field(..., description="'ACCEPTED', 'PARTIALLY_ACCEPTED', 'NEEDS_MANUAL_REVIEW', or 'REJECTED'")
    filename: str = "uploaded_book.pdf"
    total_pages: int = Field(0, ge=0)
    pages_with_usable_text: int = Field(0, ge=0)
    pages_empty: int = Field(0, ge=0)
    pages_ocr_extracted: int = Field(0, ge=0)
    pages_needing_manual_review: int = Field(0, ge=0)
    pages_with_encoding_issues: int = Field(0, ge=0)
    overall_quality_score: float = Field(0.0, ge=0.0, le=1.0)
    overall_arabic_ratio: float = Field(0.0, ge=0.0, le=1.0)
    total_characters_extracted: int = Field(0, ge=0)
    total_arabic_characters: int = Field(0, ge=0)
    file_size_bytes: int = Field(0, ge=0)
    sha256_hash: str = ""
    rejection_reasons: List[str] = Field(default_factory=list)
    warning_messages: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    page_details: List[PageValidationResult] = Field(default_factory=list)


class PdfUploadMetadata(BaseModel):
    """
    Admin metadata provided during PDF upload.
    """
    book_id: Optional[str] = None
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
    Unified canonical response returned to both administrator web tools and the Android client
    after PDF validation, Google Cloud Storage persistence, and PostgreSQL indexing.
    """
    book_id: Optional[str] = None
    volume_id: Optional[str] = None
    job_id: Optional[str] = None
    job_status: str = "completed"
    book_title_arabic: str = ""
    title_arabic: str = ""
    title_english: str = ""
    volume_number: int = 1
    status: str = "ACCEPTED"
    processing_status: str = "READY"
    total_pages_inspected: int = 0
    valid_arabic_pages_indexed: int = 0
    scanned_or_empty_pages_rejected: int = 0
    ocr_pages_processed: int = 0
    pages_needing_manual_review: int = 0
    sha256_hash: str = ""
    storage_uri: Optional[str] = None
    gcs_bucket_name: Optional[str] = None
    gcs_object_name: Optional[str] = None
    book: BookRead
    volume: BookVolumeRead
    validation_report: PdfValidationReport
    pages_saved: int = 0
    statements_extracted: int = 0
    citations_verified: int = 0
    message: str = ""

    def __init__(self, **data: Any):
        if "book" in data and data["book"] is not None and not isinstance(data["book"], (dict, BookRead)):
            data["book"] = BookRead.model_validate(data["book"])
        if "volume" in data and data["volume"] is not None and not isinstance(data["volume"], (dict, BookVolumeRead)):
            data["volume"] = BookVolumeRead.model_validate(data["volume"])
        super().__init__(**data)


