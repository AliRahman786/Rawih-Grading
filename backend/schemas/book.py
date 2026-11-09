from datetime import datetime
from typing import Optional, List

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


class BookVolumeBase(BaseModel):
    volume_number: int = Field(..., ge=1)
    volume_title: Optional[str] = None
    total_pages: int = Field(default=0, ge=0)
    pdf_storage_path: Optional[str] = None
    file_size_bytes: Optional[int] = None
    pdf_sha256: Optional[str] = None


class BookVolumeRead(BookVolumeBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    book_id: str
    created_at: datetime
    updated_at: datetime


class BookPageBase(BaseModel):
    pdf_page_number: int = Field(..., ge=1)
    printed_page_number: Optional[int] = None
    page_text_arabic: str
    character_count: int = 0
    is_text_layer_valid: bool = True


class BookPageRead(BookPageBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    book_id: str
    volume_id: str
    created_at: datetime


class BookBase(BaseModel):
    slug: str = Field(..., max_length=128)
    title_arabic: str = Field(..., max_length=255)
    title_english: str = Field(..., max_length=255)
    author_arabic: str = Field(..., max_length=255)
    author_english: str = Field(..., max_length=255)
    author_death_year_hijri: Optional[int] = None
    edition: Optional[str] = None
    publisher: Optional[str] = None
    editor: Optional[str] = None
    publication_year: Optional[int] = None
    copyright_info: Optional[str] = None
    total_volumes: int = Field(default=1, ge=1)
    is_verified: bool = False
    description: Optional[str] = None


class BookCreate(BookBase):
    id: Optional[str] = None


class BookRead(BookBase):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    updated_at: datetime


class BookDetailRead(BookRead):
    volumes: List[BookVolumeRead] = []
