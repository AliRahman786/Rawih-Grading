import uuid
from sqlalchemy import Column, String, Integer, Text, ForeignKey, Index
from sqlalchemy.orm import relationship
from backend.models.base import TimeStampedModel


class ScholarlyStatement(TimeStampedModel):
    """
    8. scholarly_statements:
    Stores individual Jarh wa Ta'dil assessments made by classical scholars on specific narrators.
    CRITICAL SCHOLARLY INTEGRITY RULE:
    - Never automatically combines contradictory assessments (e.g. Ibn Ma'in calling a narrator Thiqah
      and Abu Hatim calling him Layyin al-Hadith are preserved as separate distinct records).
    - Preserves scholar identity, evaluation category, verbatim Arabic quotation, and English commentary.
    """
    __tablename__ = "scholarly_statements"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    narrator_id = Column(String(36), ForeignKey("narrators.id", ondelete="CASCADE"), nullable=False, index=True)
    scholar_id = Column(String(36), ForeignKey("scholars.id", ondelete="SET NULL"), nullable=True, index=True)

    scholar_name_arabic = Column(String(255), nullable=False, index=True)
    scholar_name_english = Column(String(255), nullable=False, index=True)
    scholar_death_year_hijri = Column(Integer, nullable=True, index=True)

    # Classification: TA'DIL (praise/trustworthy), JARH (criticism/weakness), NEUTRAL, DISPUTED
    verdict_type = Column(String(32), nullable=False, index=True)
    grade_term_arabic = Column(String(128), nullable=False, index=True)  # e.g., ثقة, ثقة ثبت, صدوق, ضعيف, متروك
    grade_term_english = Column(String(128), nullable=False, index=True)  # e.g., Thiqah, Thiqah Thabt, Saduq, Da'if, Matruk

    # Attribution classification:
    # 1. DIRECT_STATEMENT: Author assesses directly (e.g. "قلت: هو ثقة")
    # 2. QUOTATION: Author quotes another scholar (e.g. "وقال ابن معين: ثقة", "عن أحمد: ضعيف")
    # 3. EDITORIAL_COMMENTARY: Tahqiq/editor commentary (e.g. "قال المحقق: إسناده حسن")
    # 4. UNCERTAIN_ATTRIBUTION: Ambiguous speaker or passive form (e.g. "وقيل: فيه لين")
    attribution_type = Column(String(32), default="DIRECT_STATEMENT", nullable=False, index=True)

    # Extraction confidence (0.0 to 1.0) and administrative verification state
    extraction_confidence = Column(Integer, default=100, nullable=False)  # Percentage 0-100
    verification_status = Column(String(32), default="pending_review", nullable=False, index=True)  # pending_review, verified, rejected, corrected

    statement_arabic = Column(Text, nullable=False)  # Verbatim assessment phrase from the scholar
    statement_english = Column(Text, nullable=True)  # Scholarly translation or explanation
    statement_roman_urdu = Column(Text, nullable=True)  # Optional Roman Urdu translation

    # Relationships
    narrator = relationship("Narrator", back_populates="statements")
    scholar = relationship("Scholar", back_populates="statements")
    citations = relationship("Citation", back_populates="statement", cascade="all, delete-orphan")

    def __init__(self, **kwargs):
        kwargs.setdefault("attribution_type", "DIRECT_STATEMENT")
        kwargs.setdefault("extraction_confidence", 100)
        kwargs.setdefault("verification_status", "pending_review")
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return f"<ScholarlyStatement id={self.id} scholar={self.scholar_name_english} narrator_id={self.narrator_id} grade={self.grade_term_english}>"


class Citation(TimeStampedModel):
    """
    9. citations:
    Connects a scholarly assessment directly to its tangible textual source in an original book.
    CRITICAL EVIDENCE RULE:
    - Must record: Book, Volume, Printed Page, physical PDF Page, and exact surrounding Arabic passage.
    - Prevents inventing references or detached claims.
    """
    __tablename__ = "citations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    statement_id = Column(String(36), ForeignKey("scholarly_statements.id", ondelete="CASCADE"), nullable=False, index=True)
    book_id = Column(String(36), ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True)
    volume_id = Column(String(36), ForeignKey("book_volumes.id", ondelete="CASCADE"), nullable=False, index=True)
    page_id = Column(String(36), ForeignKey("book_pages.id", ondelete="CASCADE"), nullable=False, index=True)

    volume_number = Column(Integer, nullable=False)
    printed_page_number = Column(Integer, nullable=True)  # Manuscript / printed edition page
    pdf_page_number = Column(Integer, nullable=False, index=True)  # Exact physical PDF page number

    arabic_passage = Column(Text, nullable=False)  # Verbatim source passage extracted from the page text
    start_char_offset = Column(Integer, nullable=True)  # Offset within the BookPage text layer
    end_char_offset = Column(Integer, nullable=True)

    # Technical Citation Verification:
    # VERIFIED: All 7 physical/textual integrity conditions confirmed against indexed book page.
    # UNVERIFIED: Missing book, volume, physical PDF page, passage mismatch, or narrator discrepancy.
    verification_status = Column(String(32), default="UNVERIFIED", nullable=False, index=True)  # VERIFIED, UNVERIFIED
    verification_failure_reasons = Column(Text, nullable=True)  # Detailed verification audit log
    pdf_page_url = Column(String(512), nullable=True)  # Direct deep link to the original physical PDF page

    # Relationships
    statement = relationship("ScholarlyStatement", back_populates="citations")
    book = relationship("Book", back_populates="citations")
    volume = relationship("BookVolume", back_populates="citations")
    page = relationship("BookPage", back_populates="citations")

    def __init__(self, **kwargs):
        kwargs.setdefault("verification_status", "UNVERIFIED")
        super().__init__(**kwargs)

    def __repr__(self) -> str:
        return f"<Citation id={self.id} statement_id={self.statement_id} vol={self.volume_number} pdf_pg={self.pdf_page_number}>"

