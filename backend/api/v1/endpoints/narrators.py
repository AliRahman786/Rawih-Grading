from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, Query, status
try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
except ImportError:
    Session = None
    get_db = lambda: None

from backend.api.v1.endpoints.auth import require_admin
from backend.schemas.narrator import (
    NarratorCreate,
    NarratorUpdate,
    NarratorDetailRead,
    NarratorRead,
    NarratorAliasCreate,
    NarratorAliasRead,
    NarratorMatchResult,
    DuplicateCandidate,
)
from backend.schemas.user import UserProfileResponse
from backend.services.narrator_service import NarratorService
from backend.services.narrator_identity_service import NarratorIdentityService

router = APIRouter()


@router.get(
    "/search",
    response_model=List[NarratorMatchResult],
    summary="Multi-lingual Narrator Search with Confidence Scoring",
    description="Searches narrators across Arabic, English, and Roman Urdu with match confidence ranking."
)
def search_narrators(
    q: str = Query(..., min_length=1, description="Search query in Arabic, English, or Roman Urdu (e.g. محمد بن إسماعيل, Muhammad bin Ismail)"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db)
):
    """
    Returns ranked candidate matches with confidence scores (1.0 to 0.40) and match reasoning.
    Never merges candidates automatically when identity is ambiguous.
    """
    return NarratorIdentityService.search_with_confidence(db, query_text=q, limit=limit)


@router.get(
    "",
    response_model=List[NarratorRead],
    summary="List Narrators",
    description="Retrieve paginated Hadith narrators filtered by search query or generation."
)
def list_narrators(
    q: Optional[str] = Query(None, description="Search term across Arabic name, English name, kunya, or tabaqah"),
    tabaqah: Optional[str] = Query(None, description="Filter by generational era (e.g. Sahabi, Tabi'i, Tabi' al-Tabi'in)"),
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(50, ge=1, le=100, description="Number of records to return"),
    db: Session = Depends(get_db)
):
    return NarratorService.get_all(db, query=q, tabaqah=tabaqah, skip=skip, limit=limit)


@router.get(
    "/duplicates",
    response_model=List[DuplicateCandidate],
    summary="Detect Duplicate Narrator Identities (Admin Only)",
    description="Identifies potential duplicate narrator entries for administrator academic review."
)
def detect_duplicate_identities(
    limit: int = Query(50, ge=1, le=100),
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Flags potential duplicates with shared death years, identical generations, or matching normalized names.
    Requires manual review before any merging.
    """
    return NarratorIdentityService.detect_duplicate_candidates(db, limit=limit)


@router.get(
    "/{narrator_id}",
    response_model=NarratorDetailRead,
    summary="Get Narrator Details",
    description="Retrieve full biographical and Jarh wa Ta'dil scholarly statements with book citations."
)
def get_narrator(
    narrator_id: str,
    db: Session = Depends(get_db)
):
    narrator = NarratorService.get_by_id(db, narrator_id)
    if not narrator:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Narrator with ID '{narrator_id}' not found in Asma-ur-Rijal registry"
        )
    return narrator


@router.post(
    "",
    response_model=NarratorRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register Narrator (Admin Only)",
    description="Creates a new canonical narrator record."
)
def create_narrator(
    narrator_in: NarratorCreate,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    if narrator_in.id:
        existing = NarratorService.get_by_id(db, narrator_in.id)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Narrator with ID '{narrator_in.id}' already exists"
            )
    return NarratorService.create(db, narrator_in)


@router.patch(
    "/{narrator_id}",
    response_model=NarratorRead,
    summary="Administrator Manual Correction",
    description="Applies manual corrections to canonical narrator information, Kunya, or Nasab."
)
def update_narrator(
    narrator_id: str,
    update_in: NarratorUpdate,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    try:
        return NarratorIdentityService.update_narrator(db, narrator_id=narrator_id, update_in=update_in)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post(
    "/{narrator_id}/aliases",
    response_model=NarratorAliasRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add Verified Narrator Alias (Admin Only)",
    description="Attaches an authentic alias or variant spelling to an existing narrator record."
)
def add_narrator_alias(
    narrator_id: str,
    alias_in: NarratorAliasCreate,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    try:
        return NarratorIdentityService.add_alias(db, narrator_id=narrator_id, alias_in=alias_in)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.delete(
    "/aliases/{alias_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove Narrator Alias (Admin Only)",
    description="Removes an incorrect or spurious alias."
)
def delete_narrator_alias(
    alias_id: str,
    current_admin: UserProfileResponse = Depends(require_admin),
    db: Session = Depends(get_db)
):
    deleted = NarratorIdentityService.remove_alias(db, alias_id=alias_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Alias '{alias_id}' not found.")
    return None
