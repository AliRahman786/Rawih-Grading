from datetime import datetime
from typing import List, Optional

try:
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self):
            return self.__dict__
    def Field(default=None, **kwargs):
        return default
    def ConfigDict(**kwargs):
        return {}

from backend.schemas.narrator import NarratorRead


class BookReferenceItem(BaseModel):
    """
    Source reference information for a retrieved passage from an indexed book volume.
    """
    model_config = ConfigDict(from_attributes=True)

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


class SearchEngineResponse(BaseModel):
    """
    End-to-end response from the RawihGrading narrator search engine.
    """
    query: str
    query_language: str
    normalized_query: str
    total_narrators_matched: int
    total_references_found: int
    page: int
    limit: int
    results: List[NarratorSearchResult] = []
