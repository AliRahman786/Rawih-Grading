from datetime import datetime
from typing import Optional

try:
    from pydantic import BaseModel, ConfigDict, Field
except ImportError:
    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
        def model_dump(self, **kwargs):
            return self.__dict__

    def Field(default=None, **kwargs):
        return default

    def ConfigDict(**kwargs):
        return {}


class CitationBase(BaseModel):
    book_id: str
    volume_id: str
    page_id: str
    volume_number: int = Field(..., ge=1)
    printed_page_number: Optional[int] = None
    pdf_page_number: int = Field(..., ge=1)
    arabic_passage: str
    start_char_offset: Optional[int] = None
    end_char_offset: Optional[int] = None
    verification_status: str = Field(default="UNVERIFIED", description="VERIFIED or UNVERIFIED")
    verification_failure_reasons: Optional[str] = None
    pdf_page_url: Optional[str] = None


class CitationCreate(CitationBase):
    id: Optional[str] = None
    statement_id: str


class CitationRead(CitationBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    statement_id: str
    created_at: datetime


class CitationVerificationReport(BaseModel):
    """
    Detailed audit outcome of the 7-point citation verification check.
    Distinguishes technical source verification from independent scholarly authentication.
    """
    citation_id: str
    statement_id: str
    is_technically_verified: bool
    status: str = Field(..., description="VERIFIED or UNVERIFIED")
    checks: dict[str, bool] = Field(default_factory=dict)
    failure_reasons: list[str] = Field(default_factory=list)
    pdf_page_url: Optional[str] = None
    scholarly_authentication_note: str = (
        "Technical source verification confirms verbatim presence on the physical indexed page. "
        "It does not represent independent theological/scholarly endorsement of the narrator's reliability."
    )


class ScholarlyStatementBase(BaseModel):
    scholar_name_arabic: str = Field(..., max_length=255)
    scholar_name_english: str = Field(..., max_length=255)
    scholar_death_year_hijri: Optional[int] = None
    verdict_type: str = Field(..., description="TA'DIL, JARH, NEUTRAL, DISPUTED")
    grade_term_arabic: str = Field(..., max_length=128)
    grade_term_english: str = Field(..., max_length=128)
    attribution_type: str = Field(default="DIRECT_STATEMENT", description="DIRECT_STATEMENT, QUOTATION, EDITORIAL_COMMENTARY, UNCERTAIN_ATTRIBUTION")
    extraction_confidence: int = Field(default=100, ge=0, le=100)
    verification_status: str = Field(default="pending_review", description="pending_review, verified, rejected, corrected")
    statement_arabic: str
    statement_english: Optional[str] = None
    statement_roman_urdu: Optional[str] = None


class ScholarlyStatementCreate(ScholarlyStatementBase):
    id: Optional[str] = None
    narrator_id: str


class ScholarlyStatementUpdate(BaseModel):
    scholar_name_arabic: Optional[str] = Field(None, max_length=255)
    scholar_name_english: Optional[str] = Field(None, max_length=255)
    scholar_death_year_hijri: Optional[int] = None
    verdict_type: Optional[str] = None
    grade_term_arabic: Optional[str] = None
    grade_term_english: Optional[str] = None
    attribution_type: Optional[str] = None
    extraction_confidence: Optional[int] = None
    verification_status: Optional[str] = None
    statement_arabic: Optional[str] = None
    statement_english: Optional[str] = None
    statement_roman_urdu: Optional[str] = None


class ScholarlyStatementRead(ScholarlyStatementBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    narrator_id: str
    created_at: datetime
    citations: list[CitationRead] = []
