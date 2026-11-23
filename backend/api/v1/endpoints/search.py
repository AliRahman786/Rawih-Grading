from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas.search import DeterministicSearchResponse
from backend.services.search_engine import DeterministicRijalSearchEngine

router = APIRouter()


@router.get(
    "",
    response_model=DeterministicSearchResponse,
    summary="Deterministic Hadith Narrator (Rijal) Search Engine",
    description=(
        "100% deterministic, zero-hallucination SQL search over Neon PostgreSQL `narrator_refs` "
        "and `narrator_aliases` using `pg_trgm` GIN indexes. Never invokes LLMs or AI during search. "
        "Weighted ranking: exact alias/heading match (10.0x) > heading/alias trigram similarity (5.0x) > body match (1.0x)."
    ),
)
def search_narrators_and_passages(
    q: str = Query(..., description="Arabic narrator search query (normalized identically to ETL index)"),
    book_title: Optional[str] = Query(None, description="Optional exact book_title filter from GET /api/v1/books/indexed"),
    volume: Optional[str] = Query(None, description="Optional volume filter"),
    limit: int = Query(25, ge=1, le=100, description="Maximum citations to return"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: Session = Depends(get_db),
) -> DeterministicSearchResponse:
    """
    Executes a single weighted deterministic SQL query returning verbatim Arabic citations
    with exact book, volume, page, entry number, and Google Drive link provenance.
    """
    return DeterministicRijalSearchEngine.search(
        query=q,
        book_title=book_title,
        volume=volume,
        limit=limit,
        offset=offset,
        db=db,
    )
