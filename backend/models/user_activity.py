import uuid
from sqlalchemy import Column, String, Integer, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel


class Bookmark(TimeStampedModel):
    """
    11. bookmarks:
    Allows authenticated users to pin narrators or specific reference pages for rapid scholarly access.
    """
    __tablename__ = "bookmarks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    narrator_id = Column(String(36), ForeignKey("narrators.id", ondelete="CASCADE"), nullable=False, index=True)
    custom_notes = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "narrator_id", name="uq_user_narrator_bookmark"),
    )

    # Relationships
    user = relationship("User", back_populates="bookmarks")
    narrator = relationship("Narrator", back_populates="bookmarks")

    def __repr__(self) -> str:
        return f"<Bookmark id={self.id} user_id={self.user_id} narrator_id={self.narrator_id}>"


class SearchHistory(TimeStampedModel):
    """
    12. search_history:
    Maintains search queries initiated by users (in Arabic, English, or Roman Urdu).
    Supports query completion and research pattern analysis without storing sensitive data.
    """
    __tablename__ = "search_history"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    query_text = Column(String(255), nullable=False, index=True)
    query_language = Column(String(16), default="ar", nullable=False)  # ar, en, ur-ro
    results_count = Column(Integer, default=0, nullable=False)

    # Relationships
    user = relationship("User", back_populates="search_queries")

    def __repr__(self) -> str:
        return f"<SearchHistory id={self.id} user_id={self.user_id} query='{self.query_text}'>"


class ApiUsage(TimeStampedModel):
    """
    13. api_usage:
    Tracks platform API usage metrics and optional Gemini API invocations (translations and explanations).
    Enforces quota tracking and provides transparent auditability for external API usage.
    """
    __tablename__ = "api_usage"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    endpoint = Column(String(128), nullable=False, index=True)
    method = Column(String(8), nullable=False)
    status_code = Column(Integer, nullable=False)
    ip_address = Column(String(45), nullable=True)  # Supports IPv4 and IPv6
    gemini_used = Column(String(16), nullable=True)  # null, translate, explain
    tokens_consumed = Column(Integer, default=0, nullable=False)
    response_time_ms = Column(Integer, default=0, nullable=False)

    # Relationships
    user = relationship("User", back_populates="api_activities")

    def __repr__(self) -> str:
        return f"<ApiUsage id={self.id} endpoint={self.endpoint} gemini={self.gemini_used} time={self.response_time_ms}ms>"
