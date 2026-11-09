import uuid
from datetime import datetime, timezone
from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status

try:
    from sqlalchemy.orm import Session
    from backend.database import get_db
    from backend.models.user_activity import Bookmark, SearchHistory
    from backend.models.narrator import Narrator
except ImportError:
    Session = None
    get_db = lambda: None
    Bookmark = SearchHistory = Narrator = None

from backend.schemas.user import (
    BookmarkRequest,
    BookmarkResponse,
    SearchHistoryCreateRequest,
    SearchHistoryItemResponse,
    UserProfileResponse,
)
from backend.api.v1.endpoints.auth import get_current_user

router = APIRouter()

# User-scoped fallback stores for standalone / unit-test execution when db is None.
# Initialized empty — no hardcoded demo bookmarks or cross-user leakage.
_IN_MEMORY_BOOKMARKS: List[dict] = []
_IN_MEMORY_SEARCH_HISTORY: List[dict] = []


# -------------------------------------------------------------
# Bookmarks Endpoints (Strictly Isolated Per Authenticated User)
# -------------------------------------------------------------
@router.get("/bookmarks", response_model=List[BookmarkResponse], summary="List User Bookmarks")
def list_bookmarks(
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    if db and Bookmark and hasattr(db, "query"):
        rows = (
            db.query(Bookmark)
            .filter(Bookmark.user_id == user.id)
            .order_by(Bookmark.created_at.desc())
            .all()
        )
        results = []
        for row in rows:
            narrator = db.query(Narrator).filter(Narrator.id == row.narrator_id).first() if Narrator else None
            results.append(
                BookmarkResponse(
                    id=row.id,
                    user_id=row.user_id,
                    narrator_id=row.narrator_id,
                    narrator_name_arabic=getattr(narrator, "canonical_name_arabic", None) or row.narrator_id,
                    narrator_name_english=getattr(narrator, "canonical_name_english", None) or row.narrator_id,
                    kunya=getattr(narrator, "kunya_arabic", None) or "",
                    custom_notes=row.custom_notes,
                    created_at=getattr(row, "created_at", None) or datetime.now(timezone.utc)
                )
            )
        return results

    user_bms = [b for b in _IN_MEMORY_BOOKMARKS if b.get("user_id") == user.id]
    return [BookmarkResponse(**b) for b in user_bms]


@router.post("/bookmarks", response_model=BookmarkResponse, status_code=status.HTTP_201_CREATED, summary="Add Bookmark")
def add_bookmark(
    req: BookmarkRequest,
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    if db and Bookmark and hasattr(db, "query"):
        existing = (
            db.query(Bookmark)
            .filter(Bookmark.user_id == user.id, Bookmark.narrator_id == req.narrator_id)
            .first()
        )
        narrator = db.query(Narrator).filter(Narrator.id == req.narrator_id).first() if Narrator else None
        if existing:
            return BookmarkResponse(
                id=existing.id,
                user_id=existing.user_id,
                narrator_id=existing.narrator_id,
                narrator_name_arabic=getattr(narrator, "canonical_name_arabic", None) or existing.narrator_id,
                narrator_name_english=getattr(narrator, "canonical_name_english", None) or existing.narrator_id,
                kunya=getattr(narrator, "kunya_arabic", None) or "",
                custom_notes=existing.custom_notes,
                created_at=getattr(existing, "created_at", None) or datetime.now(timezone.utc)
            )

        bm_id = f"bm_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        db_bm = Bookmark(
            id=bm_id,
            user_id=user.id,
            narrator_id=req.narrator_id,
            custom_notes=req.custom_notes,
        )
        db.add(db_bm)
        db.commit()
        return BookmarkResponse(
            id=bm_id,
            user_id=user.id,
            narrator_id=req.narrator_id,
            narrator_name_arabic=getattr(narrator, "canonical_name_arabic", None) or req.narrator_id,
            narrator_name_english=getattr(narrator, "canonical_name_english", None) or req.narrator_id,
            kunya=getattr(narrator, "kunya_arabic", None) or "",
            custom_notes=req.custom_notes,
            created_at=now
        )

    for b in _IN_MEMORY_BOOKMARKS:
        if b.get("user_id") == user.id and b.get("narrator_id") == req.narrator_id:
            return BookmarkResponse(**b)

    new_bm = {
        "id": f"bm_{uuid.uuid4().hex[:8]}",
        "user_id": user.id,
        "narrator_id": req.narrator_id,
        "narrator_name_arabic": req.narrator_id,
        "narrator_name_english": req.narrator_id,
        "kunya": "",
        "custom_notes": req.custom_notes,
        "created_at": datetime.now(timezone.utc)
    }
    _IN_MEMORY_BOOKMARKS.insert(0, new_bm)
    return BookmarkResponse(**new_bm)


@router.delete("/bookmarks/{narrator_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove Bookmark")
def remove_bookmark(
    narrator_id: str,
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    if db and Bookmark and hasattr(db, "query"):
        existing = (
            db.query(Bookmark)
            .filter(Bookmark.user_id == user.id, Bookmark.narrator_id == narrator_id)
            .first()
        )
        if existing:
            db.delete(existing)
            db.commit()
        return None

    global _IN_MEMORY_BOOKMARKS
    _IN_MEMORY_BOOKMARKS = [
        b for b in _IN_MEMORY_BOOKMARKS
        if not (b.get("narrator_id") == narrator_id and b.get("user_id") == user.id)
    ]
    return None


# -------------------------------------------------------------
# Search History Endpoints (Strictly Isolated Per Authenticated User)
# -------------------------------------------------------------
@router.get("/history", response_model=List[SearchHistoryItemResponse], summary="List Search History")
def list_history(
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    if db and SearchHistory and hasattr(db, "query"):
        rows = (
            db.query(SearchHistory)
            .filter(SearchHistory.user_id == user.id)
            .order_by(SearchHistory.created_at.desc())
            .limit(50)
            .all()
        )
        return [
            SearchHistoryItemResponse(
                id=r.id,
                user_id=r.user_id,
                query_text=r.query_text,
                query_language=r.query_language,
                results_count=r.results_count,
                created_at=getattr(r, "created_at", None) or datetime.now(timezone.utc)
            )
            for r in rows
        ]

    user_hist = [h for h in _IN_MEMORY_SEARCH_HISTORY if h.get("user_id") == user.id]
    return [SearchHistoryItemResponse(**h) for h in user_hist]


@router.post("/history", response_model=SearchHistoryItemResponse, status_code=status.HTTP_201_CREATED, summary="Record Search Query")
def record_search(
    req: SearchHistoryCreateRequest,
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    clean_query = req.query_text.strip()
    if not clean_query:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Query text cannot be empty.")

    if db and SearchHistory and hasattr(db, "query"):
        h_id = f"h_{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc)
        db_hist = SearchHistory(
            id=h_id,
            user_id=user.id,
            query_text=clean_query,
            query_language=req.query_language,
            results_count=req.results_count,
        )
        db.add(db_hist)
        db.commit()
        return SearchHistoryItemResponse(
            id=h_id,
            user_id=user.id,
            query_text=clean_query,
            query_language=req.query_language,
            results_count=req.results_count,
            created_at=now
        )

    global _IN_MEMORY_SEARCH_HISTORY
    _IN_MEMORY_SEARCH_HISTORY = [
        h for h in _IN_MEMORY_SEARCH_HISTORY
        if not (h.get("query_text", "").strip() == clean_query and h.get("user_id") == user.id)
    ]

    new_h = {
        "id": f"h_{uuid.uuid4().hex[:8]}",
        "user_id": user.id,
        "query_text": clean_query,
        "query_language": req.query_language,
        "results_count": req.results_count,
        "created_at": datetime.now(timezone.utc)
    }
    _IN_MEMORY_SEARCH_HISTORY.insert(0, new_h)
    return SearchHistoryItemResponse(**new_h)


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT, summary="Clear Search History")
def clear_history(
    user: UserProfileResponse = Depends(get_current_user),
    db: Optional[Session] = Depends(get_db)
):
    if db and SearchHistory and hasattr(db, "query"):
        rows = db.query(SearchHistory).filter(SearchHistory.user_id == user.id).all()
        for r in rows:
            db.delete(r)
        db.commit()
        return None

    global _IN_MEMORY_SEARCH_HISTORY
    _IN_MEMORY_SEARCH_HISTORY = [
        h for h in _IN_MEMORY_SEARCH_HISTORY
        if h.get("user_id") != user.id
    ]
    return None
