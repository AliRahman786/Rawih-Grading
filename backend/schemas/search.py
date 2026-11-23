from datetime import datetime
from typing import Any, List, Optional
from backend.schemas._compat import BaseModel, Field

from backend.schemas.narrator import NarratorRead


class CitationSearchItem(BaseModel):
    """
    Verbatim citation row returned from Neon PostgreSQL `narrator_refs` by the
    deterministic weighted pg_trgm search engine.
    """
    id: int
    narrator_id: Optional[int] = None
    book_title: str
    edition: Optional[str] = None
    volume: str
    page: str
    entry_no: Optional[str] = None
    heading_display: str
    body_display: str
    drive_url: Optional[str] = None
    match_score: float = Field(..., ge=0.0)


class IndexedBookSummary(BaseModel):
    """
    Dynamic summary of an indexed classical book actually present in Neon `narrator_refs`.
    """
    book_title: str
    volumes: List[str] = []
    total_entries: int = 0


class DeterministicSearchResponse(BaseModel):
    """
    Deterministic, zero-hallucination search response returned by `GET /api/v1/search`.
    """
    query: str
    normalized_query: str
    book_title: Optional[str] = None
    volume: Optional[str] = None
    total_count: int = 0
    execution_time_ms: float = 0.0
    limit: int = 25
    offset: int = 0
    citations: List[CitationSearchItem] = []


class BookReferenceItem(BaseModel):
    """
    Source reference information for a retrieved passage from an indexed book volume.
    """
    page_id: str
    book_id: str
    book_title_arabic: str
    book_title_english: str
    volume_id: str
    volume_number: int
    pdf_page_number: int
    printed_page_number: Optional[int] = None
    original_arabic_passage: str
    highlighted_snippet: str
    relevance_score: float = Field(..., ge=0.0, le=1.0)
    match_type: str = Field(..., description="EXACT_PHRASE, NORMALIZED_ARABIC, PARTIAL_TOKEN, STATEMENT_CITATION")

    chapter_title: Optional[str] = None
    pdf_page_mapping_status: str = Field(
        default="EXACT_MATCH",
        description="EXACT_MATCH, UNCERTAIN_MAPPING, NO_PDF_AVAILABLE"
    )
    pdf_page_url: Optional[str] = None
    pdf_view_available: bool = True

    # Associated scholarly statement details if linked
    scholar_name_arabic: Optional[str] = None
    scholar_name_english: Optional[str] = None
    verdict_type: Optional[str] = None
    grade_term_arabic: Optional[str] = None
    grade_term_english: Optional[str] = None


class NarratorSearchResult(BaseModel):
    """
    Narrator matched in the query with their identified passages and source citations.
    """
    narrator: NarratorRead
    confidence_score: float
    matched_term: str
    matched_type: str
    references_count: int
    references: List[BookReferenceItem] = []

    def __init__(self, **data: Any):
        if "narrator" in data and data["narrator"] is not None and not isinstance(data["narrator"], (dict, NarratorRead)):
            data["narrator"] = NarratorRead.model_validate(data["narrator"])
        super().__init__(**data)


class SearchEngineResponse(BaseModel):
    """
    Legacy narrator search engine response preserved for backward-compatible callers/tests.
    """
    query: str
    query_language: str
    normalized_query: str
    total_narrators_matched: int
    total_references_found: int
    page: int
    limit: int
    results: List[NarratorSearchResult] = []
