import uuid
from sqlalchemy import Column, DateTime, String, Integer, Text, ForeignKey
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel


class IndexJob(TimeStampedModel):
    """
    10. index_jobs:
    Tracks persistent background indexing pipelines executing page-by-page extraction,
    Arabic OCR processing, manual-review queueing, narrator entity recognition, and citation verification.
    """
    __tablename__ = "index_jobs"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    book_id = Column(String(36), ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True)
    volume_id = Column(String(36), ForeignKey("book_volumes.id", ondelete="CASCADE"), nullable=True, index=True)
    initiated_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)

    status = Column(String(32), default="pending", nullable=False, index=True)  # pending, processing, completed, failed
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    total_pages_detected = Column(Integer, default=0, nullable=False)
    pages_processed = Column(Integer, default=0, nullable=False)
    ocr_pages_processed = Column(Integer, default=0, nullable=False)
    pages_needing_manual_review = Column(Integer, default=0, nullable=False)
    statements_extracted = Column(Integer, default=0, nullable=False)
    overall_quality_score = Column(Integer, default=0, nullable=False)  # 0-100 percentage
    error_log = Column(Text, nullable=True)
    processing_log = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    book = relationship("Book", back_populates="index_jobs")
    volume = relationship("BookVolume")
    initiated_by_user = relationship("User", back_populates="index_jobs")

    def __init__(self, **kwargs):
        kwargs.setdefault("status", "pending")
        kwargs.setdefault("retry_count", 0)
        kwargs.setdefault("max_retries", 3)
        kwargs.setdefault("total_pages_detected", 0)
        kwargs.setdefault("pages_processed", 0)
        kwargs.setdefault("ocr_pages_processed", 0)
        kwargs.setdefault("pages_needing_manual_review", 0)
        kwargs.setdefault("statements_extracted", 0)
        kwargs.setdefault("overall_quality_score", 0)
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return f"<IndexJob id={self.id} book_id={self.book_id} status={self.status} progress={self.pages_processed}/{self.total_pages_detected}>"


