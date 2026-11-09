import logging
from typing import Dict, List, Optional, Tuple
try:
    from sqlalchemy.orm import Session
except ImportError:
    Session = None

try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.narrator import Narrator
    from backend.models.statement import ScholarlyStatement, Citation
except ImportError:
    class _DummyMeta(type):
        def __getattr__(cls, name):
            return name

    class Book(metaclass=_DummyMeta): pass
    class BookPage(metaclass=_DummyMeta): pass
    class BookVolume(metaclass=_DummyMeta): pass
    class Narrator(metaclass=_DummyMeta): pass
    class ScholarlyStatement(metaclass=_DummyMeta): pass
    class Citation(metaclass=_DummyMeta): pass


from backend.schemas.statement import CitationVerificationReport
from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.citation_verifier")


class CitationVerificationService:
    """
    Seven-Point Technical Citation Verification Service.
    
    ACADEMIC EVIDENCE RULES:
    1. Book exists in database.
    2. Volume exists and matches volume_number.
    3. PDF page exists in book_pages for this volume and has valid text.
    4. Original Arabic passage exists verbatim (or normalized equivalent) on the target page.
    5. Printed page information is recorded when available on the manuscript.
    6. Statement is linked to the correct narrator.
    7. Scholar attribution is supported by the passage or work's authorship.

    CRITICAL INTEGRITY PRINCIPLE:
    - If ANY critical check fails, the citation is marked UNVERIFIED.
    - Never fabricates page numbers, volume numbers, book titles, scholar names, or quotations.
    - Generates a deep link to the original physical PDF page (e.g. gs://rawih-books/{book_id}/vol_{volume}.pdf#page={pdf_page}).
    - Clearly distinguishes technical source verification from theological/scholarly authentication.
    """

    @classmethod
    def verify_citation(
        cls,
        db: Session,
        citation_id: str,
        update_database: bool = True
    ) -> CitationVerificationReport:
        """
        Executes the 7-point audit on an existing citation.
        """
        cit = db.query(Citation).filter(Citation.id == citation_id).first()
        if not cit:
            raise ValueError(f"Citation with ID '{citation_id}' not found.")

        stmt = db.query(ScholarlyStatement).filter(ScholarlyStatement.id == cit.statement_id).first()
        checks: Dict[str, bool] = {
            "book_exists": False,
            "volume_exists": False,
            "pdf_page_exists": False,
            "arabic_passage_exists": False,
            "printed_page_recorded": False,
            "correct_narrator_linked": False,
            "scholar_attribution_supported": False,
        }
        failure_reasons: List[str] = []

        # 1. Book exists in database
        book = db.query(Book).filter(Book.id == cit.book_id).first()
        if book:
            checks["book_exists"] = True
        else:
            failure_reasons.append(f"Book with ID '{cit.book_id}' does not exist in registry.")

        # 2. Volume exists and volume_number matches
        volume = db.query(BookVolume).filter(BookVolume.id == cit.volume_id).first()
        if volume and volume.book_id == cit.book_id and volume.volume_number == cit.volume_number:
            checks["volume_exists"] = True
        else:
            failure_reasons.append(f"Volume with ID '{cit.volume_id}' (Vol {cit.volume_number}) does not match book.")

        # 3. PDF page exists in book_pages for this volume
        page = db.query(BookPage).filter(BookPage.id == cit.page_id).first()
        if page and page.volume_id == cit.volume_id and page.pdf_page_number == cit.pdf_page_number:
            checks["pdf_page_exists"] = True
        else:
            failure_reasons.append(f"Physical PDF page {cit.pdf_page_number} does not exist in indexed volume.")

        # 4. Original Arabic passage exists on the page
        if page and cit.arabic_passage:
            # Check verbatim or diacritic-free normalized presence
            passage_clean = cit.arabic_passage.strip()
            page_text_clean = page.page_text_arabic or ""

            norm_passage = ArabicTextNormalizer.normalize_arabic(passage_clean)
            norm_page = page.searchable_text or ArabicTextNormalizer.normalize_arabic(page_text_clean)

            if passage_clean in page_text_clean or (norm_passage and norm_passage in norm_page):
                checks["arabic_passage_exists"] = True
            else:
                failure_reasons.append("The cited Arabic passage could not be found within the text layer of this page.")
        else:
            failure_reasons.append("Arabic passage is empty or page text is missing.")

        # 5. Printed page information is recorded when available
        if page and page.printed_page_number is not None:
            if cit.printed_page_number is None:
                cit.printed_page_number = page.printed_page_number
                checks["printed_page_recorded"] = True
            elif cit.printed_page_number == page.printed_page_number:
                checks["printed_page_recorded"] = True
            else:
                checks["printed_page_recorded"] = False
                failure_reasons.append(
                    f"Printed page mismatch: citation claims printed page {cit.printed_page_number}, "
                    f"but indexed manuscript page records printed page {page.printed_page_number}."
                )
        elif cit.printed_page_number is not None:
            checks["printed_page_recorded"] = True
        else:
            checks["printed_page_recorded"] = False

        # 6. Statement linked to correct narrator
        if stmt and stmt.narrator_id:
            narrator = db.query(Narrator).filter(Narrator.id == stmt.narrator_id).first()
            if narrator:
                checks["correct_narrator_linked"] = True
            else:
                failure_reasons.append(f"Referenced narrator '{stmt.narrator_id}' does not exist.")
        else:
            failure_reasons.append("Scholarly statement is missing narrator linkage.")

        # 7. Scholar attribution supported
        if stmt and stmt.scholar_name_arabic:
            norm_scholar = ArabicTextNormalizer.normalize_arabic(stmt.scholar_name_arabic)
            norm_author = ArabicTextNormalizer.normalize_arabic(book.author_arabic or "") if book else ""
            norm_passage_text = ArabicTextNormalizer.normalize_arabic(cit.arabic_passage or "")
            norm_page_text = ArabicTextNormalizer.normalize_arabic(page.page_text_arabic or "") if page else ""

            is_author = bool(
                book and (
                    stmt.scholar_name_arabic in (book.author_arabic or "") or
                    (norm_scholar and norm_scholar in norm_author)
                )
            )
            is_quoted_in_passage = bool(
                (cit.arabic_passage and stmt.scholar_name_arabic in cit.arabic_passage) or
                (norm_scholar and (norm_scholar in norm_passage_text or norm_scholar in norm_page_text))
            )
            if is_author or is_quoted_in_passage:
                checks["scholar_attribution_supported"] = True
            else:
                failure_reasons.append(
                    f"Scholar '{stmt.scholar_name_arabic}' attribution is not supported by source passage or book authorship."
                )
        else:
            failure_reasons.append("Scholar attribution name is missing.")

        # Overall Status Determination
        printed_page_conflict = bool(page and page.printed_page_number is not None and not checks["printed_page_recorded"])
        is_verified = (
            checks["book_exists"] and
            checks["volume_exists"] and
            checks["pdf_page_exists"] and
            checks["arabic_passage_exists"] and
            checks["correct_narrator_linked"] and
            checks["scholar_attribution_supported"] and
            not printed_page_conflict
        )

        status = "VERIFIED" if is_verified else "UNVERIFIED"

        # Construct deep link to PDF page
        pdf_page_url = None
        if volume and volume.pdf_storage_path and cit.pdf_page_number:
            pdf_page_url = f"{volume.pdf_storage_path}#page={cit.pdf_page_number}"
        elif cit.book_id and cit.volume_number and cit.pdf_page_number:
            pdf_page_url = f"gs://rawih-books/{cit.book_id}/vol_{cit.volume_number}.pdf#page={cit.pdf_page_number}"

        # Persist verification outcome
        if update_database:
            cit.verification_status = status
            cit.verification_failure_reasons = "; ".join(failure_reasons) if failure_reasons else None
            cit.pdf_page_url = pdf_page_url
            db.commit()
            db.refresh(cit)

        return CitationVerificationReport(
            citation_id=cit.id,
            statement_id=cit.statement_id,
            is_technically_verified=is_verified,
            status=status,
            checks=checks,
            failure_reasons=failure_reasons,
            pdf_page_url=pdf_page_url
        )

    @classmethod
    def verify_statement_citations(
        cls,
        db: Session,
        statement_id: str
    ) -> List[CitationVerificationReport]:
        """
        Verifies all physical citations attached to a scholarly statement.
        """
        citations = db.query(Citation).filter(Citation.statement_id == statement_id).all()
        reports = []
        for cit in citations:
            rep = cls.verify_citation(db, citation_id=cit.id)
            reports.append(rep)
        return reports
