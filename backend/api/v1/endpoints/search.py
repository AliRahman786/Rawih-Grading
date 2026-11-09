from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas.search import SearchEngineResponse
from backend.services.search_engine import NarratorSearchEngine

router = APIRouter()


@router.get(
    "",
    response_model=SearchEngineResponse,
    summary="RawihGrading Narrator Search Engine",
    description="Full narrator search pipeline executing Arabic normalization, alias matching, narrator identification, and page passage retrieval with multi-parameter filtering."
)
def search_narrators_and_passages(
    q: str = Query(..., min_length=1, description="Search query in Arabic, English, or Roman Urdu (e.g. محمد بن إسماعيل, Muhammad bin Ismail, Imam Bukhari)"),
    book_id: Optional[str] = Query(None, description="Filter by specific Islamic reference book ID"),
    scholar_name: Optional[str] = Query(None, description="Filter by scholar name in Arabic or English (e.g. ابن حجر, Yahya ibn Ma'in)"),
    narrator_id: Optional[str] = Query(None, description="Filter by canonical Narrator ID"),
    assessment_type: Optional[str] = Query(None, description="Filter by verdict type (TA'DIL, JARH, NEUTRAL, DISPUTED)"),
    volume_number: Optional[int] = Query(None, ge=1, description="Filter by book volume number"),
    exact_phrase: bool = Query(False, description="Enforce strict verbatim substring matching"),
    page: int = Query(1, ge=1, description="Pagination page number"),
    limit: int = Query(10, ge=1, le=50, description="Results per page"),
    db: Session = Depends(get_db)
):
    """
    Executes the RawihGrading search pipeline without requiring a Gemini API key.
    Returns:
    - Canonical narrator identification with match confidence.
    - Verified scholarly statement citations and original book passages.
    - Physical PDF and printed manuscript page coordinates.
    - Highlighted context snippets.
    """
    return NarratorSearchEngine.execute_search(
        db=db,
        query=q,
        book_id=book_id,
        scholar_name=scholar_name,
        narrator_id=narrator_id,
        assessment_type=assessment_type,
        volume_number=volume_number,
        page=page,
        limit=limit,
        exact_phrase=exact_phrase
    )
