import logging
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.schemas.search import DeterministicSearchResponse
from backend.services.search_engine import DeterministicRijalSearchEngine

logger = logging.getLogger("rawihgrading.api.search")
router = APIRouter()


def _is_db_connectivity_error(exc: Exception) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return (
        "operationalerror" in name
        or "interfaceerror" in name
        or "pooltimeout" in name
        or "timeout" in msg
        or "connection refused" in msg
        or "server closed the connection" in msg
        or "could not connect" in msg
    )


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
    q: str = Query(..., description="Arabic or Romanized narrator search query"),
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
    try:
        return DeterministicRijalSearchEngine.search(
            query=q,
            book_title=book_title,
            volume=volume,
            limit=limit,
            offset=offset,
            db=db,
        )
    except HTTPException:
        raise
    except Exception as exc:
        error_id = uuid.uuid4().hex[:10]
        if _is_db_connectivity_error(exc):
            logger.warning(
                "Search DB connectivity error [%s] for q=%r book=%r vol=%r: %s",
                error_id, q, book_title, volume, exc,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Database is waking up or temporarily unreachable (ref: {error_id}). "
                    "Please retry your search in a few seconds."
                ),
            )
        logger.exception(
            "Search query failed [%s] for q=%r book=%r vol=%r: %s",
            error_id, q, book_title, volume, exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                f"Search query failed [{type(exc).__name__}] (ref: {error_id}): "
                f"{str(exc)[:220]}"
            ),
        )
