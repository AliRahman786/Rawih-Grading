from typing import Optional, List
from datetime import datetime

try:
    from pydantic import BaseModel, ConfigDict, Field, EmailStr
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


class UserBase(BaseModel):
    email: str = Field(..., max_length=255)
    full_name: Optional[str] = Field(None, max_length=255)
    role: str = Field(default="researcher", description="admin, researcher, viewer")


class UserLoginRequest(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=4)


class UserRegisterRequest(BaseModel):
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=4)
    full_name: Optional[str] = Field(None, max_length=255)
    role: Optional[str] = Field(default="researcher")


class FirebaseLoginRequest(BaseModel):
    id_token: str = Field(..., min_length=10, description="Firebase Authentication ID token from Android client")


class UserProfileResponse(BaseModel):
    id: str
    email: str
    full_name: Optional[str] = None
    role: str
    is_active: bool = True
    member_since: str = "1445 AH"
    narrators_studied_count: int = 0
    bookmarks_count: int = 0
    notes_count: int = 0


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class BookmarkRequest(BaseModel):
    narrator_id: str
    custom_notes: Optional[str] = None


class BookmarkResponse(BaseModel):
    id: str
    narrator_id: str
    narrator_name_arabic: Optional[str] = None
    narrator_name_english: Optional[str] = None
    kunya: Optional[str] = None
    custom_notes: Optional[str] = None
    created_at: Optional[datetime] = None


class SearchHistoryCreateRequest(BaseModel):
    query_text: str
    query_language: str = "ar"
    results_count: int = 0


class SearchHistoryItemResponse(BaseModel):
    id: str
    query_text: str
    query_language: str
    results_count: int
    created_at: Optional[datetime] = None


class PdfPageViewerResponse(BaseModel):
    book_id: str
    book_title_arabic: str
    book_title_english: str
    volume_number: int
    pdf_page_number: int
    printed_page_number: Optional[int] = None
    page_text_arabic: str
    pdf_page_url: str
