import uuid
from datetime import datetime, timezone
from typing import List, Optional
from backend.api.fastapi_compat import APIRouter, Depends, HTTPException, status
from backend.schemas.user import (
    BookmarkRequest,
    BookmarkResponse,
    SearchHistoryCreateRequest,
    SearchHistoryItemResponse,
    UserProfileResponse,
)
from backend.api.v1.endpoints.auth import get_current_user

router = APIRouter()

# In-memory storage for bookmarks and search history
_IN_MEMORY_BOOKMARKS: List[dict] = [
    {
        "id": "bm_1",
        "user_id": "u_researcher_1",
        "narrator_id": "n_zuhri",
        "narrator_name_arabic": "محمد بن مسلم بن شهاب الزهري",
        "narrator_name_english": "Muhammad ibn Muslim al-Zuhri",
        "kunya": "أبو بكر القرشي",
        "custom_notes": "First systematic compiler of Hadith by order of Umar ibn Abd al-Aziz.",
        "created_at": datetime.now(timezone.utc)
    },
    {
        "id": "bm_2",
        "user_id": "u_researcher_1",
        "narrator_id": "n_malik",
        "narrator_name_arabic": "مالك بن أنس بن مالك الأصبحي",
        "narrator_name_english": "Malik ibn Anas",
        "kunya": "أبو عبد الله المدني",
        "custom_notes": "Imam of Dar al-Hijrah and author of Al-Muwatta.",
        "created_at": datetime.now(timezone.utc)
    }
]

_IN_MEMORY_SEARCH_HISTORY: List[dict] = [
    {
        "id": "h_1",
        "user_id": "u_researcher_1",
        "query_text": "الزهري",
        "query_language": "ar",
        "results_count": 1,
        "created_at": datetime.now(timezone.utc)
    },
    {
        "id": "h_2",
        "user_id": "u_researcher_1",
        "query_text": "مالك بن أنس",
        "query_language": "ar",
        "results_count": 1,
        "created_at": datetime.now(timezone.utc)
    },
    {
        "id": "h_3",
        "user_id": "u_researcher_1",
        "query_text": "ثقة ثبت",
        "query_language": "ar",
        "results_count": 3,
        "created_at": datetime.now(timezone.utc)
    }
]


# -------------------------------------------------------------
# Bookmarks Endpoints
# -------------------------------------------------------------
@router.get("/bookmarks", response_model=List[BookmarkResponse], summary="List User Bookmarks")
def list_bookmarks(user: UserProfileResponse = Depends(get_current_user)):
    user_bms = [b for b in _IN_MEMORY_BOOKMARKS if b.get("user_id") == user.id or b.get("user_id") == "u_researcher_1"]
    return [BookmarkResponse(**b) for b in user_bms]


@router.post("/bookmarks", response_model=BookmarkResponse, status_code=status.HTTP_201_CREATED, summary="Add Bookmark")
def add_bookmark(req: BookmarkRequest, user: UserProfileResponse = Depends(get_current_user)):
    # Check if already bookmarked
    for b in _IN_MEMORY_BOOKMARKS:
        if b.get("user_id") == user.id and b.get("narrator_id") == req.narrator_id:
            return BookmarkResponse(**b)

    new_bm = {
        "id": f"bm_{uuid.uuid4().hex[:8]}",
        "user_id": user.id,
        "narrator_id": req.narrator_id,
        "narrator_name_arabic": "راوٍ محفوظ",
        "narrator_name_english": req.narrator_id,
        "kunya": "",
        "custom_notes": req.custom_notes,
        "created_at": datetime.now(timezone.utc)
    }
    _IN_MEMORY_BOOKMARKS.insert(0, new_bm)
    return BookmarkResponse(**new_bm)


@router.delete("/bookmarks/{narrator_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Remove Bookmark")
def remove_bookmark(narrator_id: str, user: UserProfileResponse = Depends(get_current_user)):
    global _IN_MEMORY_BOOKMARKS
    _IN_MEMORY_BOOKMARKS = [
        b for b in _IN_MEMORY_BOOKMARKS
        if not (b.get("narrator_id") == narrator_id and (b.get("user_id") == user.id or b.get("user_id") == "u_researcher_1"))
    ]
    return None


# -------------------------------------------------------------
# Search History Endpoints
# -------------------------------------------------------------
@router.get("/history", response_model=List[SearchHistoryItemResponse], summary="List Search History")
def list_history(user: UserProfileResponse = Depends(get_current_user)):
    user_hist = [h for h in _IN_MEMORY_SEARCH_HISTORY if h.get("user_id") == user.id or h.get("user_id") == "u_researcher_1"]
    return [SearchHistoryItemResponse(**h) for h in user_hist]


@router.post("/history", response_model=SearchHistoryItemResponse, status_code=status.HTTP_201_CREATED, summary="Record Search Query")
def record_search(req: SearchHistoryCreateRequest, user: UserProfileResponse = Depends(get_current_user)):
    # Remove older duplicate query
    global _IN_MEMORY_SEARCH_HISTORY
    _IN_MEMORY_SEARCH_HISTORY = [
        h for h in _IN_MEMORY_SEARCH_HISTORY
        if not (h.get("query_text", "").strip() == req.query_text.strip() and h.get("user_id") == user.id)
    ]

    new_h = {
        "id": f"h_{uuid.uuid4().hex[:8]}",
        "user_id": user.id,
        "query_text": req.query_text.strip(),
        "query_language": req.query_language,
        "results_count": req.results_count,
        "created_at": datetime.now(timezone.utc)
    }
    _IN_MEMORY_SEARCH_HISTORY.insert(0, new_h)
    return SearchHistoryItemResponse(**new_h)


@router.delete("/history", status_code=status.HTTP_204_NO_CONTENT, summary="Clear Search History")
def clear_history(user: UserProfileResponse = Depends(get_current_user)):
    global _IN_MEMORY_SEARCH_HISTORY
    _IN_MEMORY_SEARCH_HISTORY = [
        h for h in _IN_MEMORY_SEARCH_HISTORY
        if not (h.get("user_id") == user.id or h.get("user_id") == "u_researcher_1")
    ]
    return None
