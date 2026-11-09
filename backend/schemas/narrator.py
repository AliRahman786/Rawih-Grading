from datetime import datetime
from typing import List, Optional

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

from backend.schemas.statement import ScholarlyStatementRead


class NarratorAliasBase(BaseModel):
    alias_arabic: str = Field(..., max_length=255)
    alias_english: Optional[str] = Field(None, max_length=255)
    alias_type: str = Field(default="alternative_name", max_length=64)


class NarratorAliasCreate(NarratorAliasBase):
    pass


class NarratorAliasRead(NarratorAliasBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    narrator_id: str


class NarratorRelationshipBase(BaseModel):
    related_narrator_id: str
    relationship_type: str = Field(..., max_length=64)
    transmission_status: str = Field(default="verified_sama", max_length=64)
    notes: Optional[str] = None


class NarratorRelationshipRead(NarratorRelationshipBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    narrator_id: str


class NarratorBase(BaseModel):
    canonical_name_arabic: Optional[str] = Field(None, max_length=255)
    canonical_name_english: Optional[str] = Field(None, max_length=255)
    name_arabic: Optional[str] = Field(None, max_length=255)
    name_english: Optional[str] = Field(None, max_length=255)
    kunya_arabic: Optional[str] = Field(None, max_length=128)
    kunya_english: Optional[str] = Field(None, max_length=128)
    kunya: Optional[str] = Field(None, max_length=128)
    laqab_arabic: Optional[str] = Field(None, max_length=128)
    nasab_arabic: Optional[str] = None
    tabaqah: Optional[str] = Field(None, max_length=128)
    generation: Optional[str] = Field(None, max_length=128)
    overall_grade_arabic: Optional[str] = None
    overall_grade_english: Optional[str] = None
    birth_year_hijri: Optional[int] = None
    death_year_hijri: Optional[int] = None
    places_of_stay: Optional[str] = Field(None, max_length=255)
    biography_summary: Optional[str] = None
    biography: Optional[str] = None


class NarratorCreate(NarratorBase):
    id: Optional[str] = None


class NarratorUpdate(BaseModel):
    canonical_name_arabic: Optional[str] = Field(None, max_length=255)
    canonical_name_english: Optional[str] = Field(None, max_length=255)
    kunya_arabic: Optional[str] = Field(None, max_length=128)
    kunya_english: Optional[str] = Field(None, max_length=128)
    laqab_arabic: Optional[str] = Field(None, max_length=128)
    nasab_arabic: Optional[str] = None
    tabaqah: Optional[str] = Field(None, max_length=128)
    birth_year_hijri: Optional[int] = None
    death_year_hijri: Optional[int] = None
    places_of_stay: Optional[str] = Field(None, max_length=255)
    biography_summary: Optional[str] = None


class NarratorRead(NarratorBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    normalized_search_name: Optional[str] = None
    normalized_search_translit: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class NarratorDetailRead(NarratorRead):
    aliases: List[NarratorAliasRead] = []
    teacher_relationships: List[NarratorRelationshipRead] = []
    statements: List[ScholarlyStatementRead] = []
    evaluations: List[ScholarlyStatementRead] = []


class NarratorMatchResult(BaseModel):
    """
    Search and identity matching response with confidence scoring and match rationale.
    """
    narrator: NarratorRead
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Match confidence (0.0 to 1.0)")
    match_type: str = Field(..., description="EXACT_CANONICAL, EXACT_ALIAS, NORMALIZED_ARABIC, TRANSLITERATION, NASAB_MATCH, FUZZY_TOKEN")
    matched_term: str = Field(..., description="The specific name or alias term that matched")
    explanation: str = Field(..., description="Academic match explanation")


class DuplicateCandidate(BaseModel):
    """
    Potential duplicate identity detected for administrator review.
    """
    narrator_a: NarratorRead
    narrator_b: NarratorRead
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    reasons: List[str] = []
    recommendation: str = "MANUAL_REVIEW_REQUIRED"
