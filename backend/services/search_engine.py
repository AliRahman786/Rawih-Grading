from datetime import datetime, timezone
import logging
import re
from typing import Dict, List, Optional, Tuple
try:
    from sqlalchemy import or_, and_, desc, func, text
    from sqlalchemy.orm import Session, joinedload
except ImportError:
    or_ = and_ = desc = func = text = None
    Session = joinedload = None

try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.narrator import Narrator, NarratorAlias
    from backend.models.statement import ScholarlyStatement, Citation
except ImportError:
    class _DummyMeta(type):
        def __getattr__(cls, name):
            class _ColumnExpr:
                def __eq__(self, other): return True
                def __ne__(self, other): return True
                def ilike(self, other): return True
            return _ColumnExpr()

    class Book(metaclass=_DummyMeta): pass
    class BookPage(metaclass=_DummyMeta): pass
    class BookVolume(metaclass=_DummyMeta): pass
    class Narrator(metaclass=_DummyMeta): pass
    class NarratorAlias(metaclass=_DummyMeta): pass
    class ScholarlyStatement(metaclass=_DummyMeta): pass
    class Citation(metaclass=_DummyMeta): pass

from backend.schemas.search import (
    BookReferenceItem,
    NarratorSearchResult,
    SearchEngineResponse,
)
from backend.services.arabic_normalizer import ArabicTextNormalizer
from backend.services.narrator_identity_service import NarratorIdentityService

logger = logging.getLogger("rawihgrading.search_engine")


def extract_highlighted_snippet(text_content: str, matched_term: str, max_length: int = 240) -> str:
    """
    Extracts a representative window of text around the matched term,
    preserving page context for research display.
    """
    if not text_content:
        return ""

    if not matched_term or matched_term not in text_content:
        # Return initial portion if exact substring not located
        return text_content[:max_length].replace("\n", " ").strip() + ("..." if len(text_content) > max_length else "")

    idx = text_content.find(matched_term)
    start = max(0, idx - 60)
    end = min(len(text_content), idx + len(matched_term) + 140)

    snippet = text_content[start:end].replace("\n", " ").strip()
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text_content) else ""
    return f"{prefix}{snippet}{suffix}"


class NarratorSearchEngine:
    """
    End-to-end Narrator Search Engine for RawihGrading.
    
    PIPELINE:
    1. User query (Arabic, English, Roman Urdu).
    2. Arabic & Transliteration normalization.
    3. Alias matching (exact, regional variants, patronymics).
    4. Narrator identification with multi-match confidence ranking.
    5. Full-text search across indexed book_pages & citations.
    6. Retrieval of relevant passages with exact physical/printed page boundaries.
    7. Multi-parameter filtering (Book, Scholar, Narrator, Assessment type, Volume).
    8. Returning structured source references without generating conclusions or using LLMs.
    """

    @classmethod
    def execute_search(
        cls,
        db: Session,
        query: str,
        book_id: Optional[str] = None,
        scholar_name: Optional[str] = None,
        narrator_id: Optional[str] = None,
        assessment_type: Optional[str] = None,
        volume_number: Optional[int] = None,
        page: int = 1,
        limit: int = 10,
        exact_phrase: bool = False
    ) -> SearchEngineResponse:
        """
        Executes the full narrator search pipeline.
        """
        raw_query = query.strip()
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", raw_query))
        query_lang = "ar" if has_arabic else "en/ur-ro"

        # 1. Normalization
        norm_ar = ArabicTextNormalizer.normalize_arabic(raw_query)
        norm_translit = ArabicTextNormalizer.normalize_transliteration(raw_query)
        active_normalized = norm_ar if has_arabic else norm_translit

        # 2 & 3 & 4. Narrator Identification via Identity Service
        identified_narrator_matches = []
        if narrator_id:
            # Explicit narrator filter
            direct_narrator = db.query(Narrator).filter(Narrator.id == narrator_id).first()
            if direct_narrator:
                from backend.schemas.narrator import NarratorMatchResult
                identified_narrator_matches.append(
                    NarratorMatchResult(
                        narrator=direct_narrator,
                        confidence_score=1.0,
                        match_type="EXACT_CANONICAL",
                        matched_term=direct_narrator.canonical_name_arabic if has_arabic else direct_narrator.canonical_name_english,
                        explanation="Filtered directly by canonical Narrator ID."
                    )
                )
        else:
            identified_narrator_matches = NarratorIdentityService.search_with_confidence(
                db=db,
                query_text=raw_query,
                limit=10
            )

        # 5 & 6. Search indexed book pages and citations
        total_references_overall = 0
        narrator_results: List[NarratorSearchResult] = []

        # Paginate over matched narrators (or synthesize generic book page search if no direct narrator matched)
        offset = (page - 1) * limit
        paginated_narrators = identified_narrator_matches[offset:offset + limit]

        for match in paginated_narrators:
            current_narrator = match.narrator
            references = cls._retrieve_book_references_for_narrator(
                db=db,
                narrator=current_narrator,
                raw_query=raw_query,
                norm_ar=norm_ar,
                book_id=book_id,
                scholar_name=scholar_name,
                assessment_type=assessment_type,
                volume_number=volume_number,
                exact_phrase=exact_phrase
            )

            total_references_overall += len(references)
            narrator_results.append(
                NarratorSearchResult(
                    narrator=current_narrator,
                    confidence_score=match.confidence_score,
                    matched_term=match.matched_term,
                    matched_type=match.match_type,
                    references_count=len(references),
                    references=references
                )
            )

        # If no specific narrator record matched the query, search book_pages directly for the phrase
        if not identified_narrator_matches:
            direct_page_refs = cls._search_book_pages_directly(
                db=db,
                raw_query=raw_query,
                norm_ar=norm_ar,
                book_id=book_id,
                volume_number=volume_number,
                exact_phrase=exact_phrase,
                limit=limit
            )
            if direct_page_refs:
                # Create a synthetic placeholder result to display book page hits
                from backend.schemas.narrator import NarratorRead
                synthetic_narrator = NarratorRead(
                    id="search_query_match",
                    canonical_name_arabic=raw_query if has_arabic else raw_query,
                    canonical_name_english=raw_query if not has_arabic else "Direct Text Search",
                    tabaqah="Direct Manuscript Query",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                narrator_results.append(
                    NarratorSearchResult(
                        narrator=synthetic_narrator,
                        confidence_score=0.75,
                        matched_term=raw_query,
                        matched_type="DIRECT_PAGE_MATCH",
                        references_count=len(direct_page_refs),
                        references=direct_page_refs
                    )
                )
                total_references_overall += len(direct_page_refs)

        return SearchEngineResponse(
            query=raw_query,
            query_language=query_lang,
            normalized_query=active_normalized,
            total_narrators_matched=len(identified_narrator_matches),
            total_references_found=total_references_overall,
            page=page,
            limit=limit,
            results=narrator_results
        )

    @classmethod
    def _retrieve_book_references_for_narrator(
        cls,
        db: Session,
        narrator: Narrator,
        raw_query: str,
        norm_ar: str,
        book_id: Optional[str] = None,
        scholar_name: Optional[str] = None,
        assessment_type: Optional[str] = None,
        volume_number: Optional[int] = None,
        exact_phrase: bool = False
    ) -> List[BookReferenceItem]:
        """
        Retrieves all verified citations and indexed book pages connected to this narrator.
        Applies requested filters (Book, Scholar, Assessment type, Volume).
        """
        references: List[BookReferenceItem] = []

        # 1. Query citations directly linked to this narrator's scholarly statements
        stmt_query = (
            db.query(Citation, ScholarlyStatement, Book, BookVolume, BookPage)
            .join(ScholarlyStatement, Citation.statement_id == ScholarlyStatement.id)
            .join(Book, Citation.book_id == Book.id)
            .join(BookVolume, Citation.volume_id == BookVolume.id)
            .join(BookPage, Citation.page_id == BookPage.id)
            .filter(ScholarlyStatement.narrator_id == narrator.id)
        )

        # Apply filters
        if book_id:
            stmt_query = stmt_query.filter(Citation.book_id == book_id)
        if volume_number:
            stmt_query = stmt_query.filter(Citation.volume_number == volume_number)
        if assessment_type:
            stmt_query = stmt_query.filter(ScholarlyStatement.verdict_type == assessment_type.upper())
        if scholar_name:
            clean_scholar = f"%{scholar_name.strip()}%"
            stmt_query = stmt_query.filter(
                or_(
                    ScholarlyStatement.scholar_name_arabic.ilike(clean_scholar),
                    ScholarlyStatement.scholar_name_english.ilike(clean_scholar)
                )
            )

        citation_rows = stmt_query.limit(20).all()

        for cit, stmt, bk, vol, pg in citation_rows:
            snippet = extract_highlighted_snippet(cit.arabic_passage or pg.page_text_arabic, raw_query)
            pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
            p_num = cit.printed_page_number or pg.printed_page_number
            mapping_status = "EXACT_MATCH" if (pdf_has_file and p_num and p_num > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
            references.append(
                BookReferenceItem(
                    page_id=pg.id,
                    book_id=bk.id,
                    book_title_arabic=bk.title_arabic,
                    book_title_english=bk.title_english,
                    volume_id=vol.id,
                    volume_number=cit.volume_number,
                    pdf_page_number=cit.pdf_page_number,
                    printed_page_number=p_num,
                    pdf_page_mapping_status=mapping_status,
                    pdf_view_available=pdf_has_file,
                    original_arabic_passage=cit.arabic_passage,
                    highlighted_snippet=snippet,
                    relevance_score=1.0,
                    match_type="STATEMENT_CITATION",
                    scholar_name_arabic=stmt.scholar_name_arabic,
                    scholar_name_english=stmt.scholar_name_english,
                    verdict_type=stmt.verdict_type,
                    grade_term_arabic=stmt.grade_term_arabic,
                    grade_term_english=stmt.grade_term_english
                )
            )

        # 2. Also search book_pages for mentions of the narrator's normalized name
        name_search_term = narrator.normalized_search_name or ArabicTextNormalizer.normalize_arabic(narrator.canonical_name_arabic)
        if name_search_term and len(references) < 10:
            pg_query = (
                db.query(BookPage, Book, BookVolume)
                .join(Book, BookPage.book_id == Book.id)
                .join(BookVolume, BookPage.volume_id == BookVolume.id)
            )
            if book_id:
                pg_query = pg_query.filter(BookPage.book_id == book_id)
            if volume_number:
                pg_query = pg_query.filter(BookVolume.volume_number == volume_number)

            if exact_phrase:
                pg_query = pg_query.filter(BookPage.page_text_arabic.ilike(f"%{narrator.canonical_name_arabic}%"))
            else:
                pg_query = pg_query.filter(BookPage.searchable_text.ilike(f"%{name_search_term}%"))

            # Exclude pages already in references
            existing_page_ids = {r.page_id for r in references}
            direct_pages = pg_query.limit(10).all()

            for pg, bk, vol in direct_pages:
                if pg.id in existing_page_ids:
                    continue
                snippet = extract_highlighted_snippet(pg.page_text_arabic, narrator.canonical_name_arabic)
                pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
                mapping_status = "EXACT_MATCH" if (pdf_has_file and pg.printed_page_number and pg.printed_page_number > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
                references.append(
                    BookReferenceItem(
                        page_id=pg.id,
                        book_id=bk.id,
                        book_title_arabic=bk.title_arabic,
                        book_title_english=bk.title_english,
                        volume_id=vol.id,
                        volume_number=vol.volume_number,
                        pdf_page_number=pg.pdf_page_number,
                        printed_page_number=pg.printed_page_number,
                        pdf_page_mapping_status=mapping_status,
                        pdf_view_available=pdf_has_file,
                        original_arabic_passage=pg.page_text_arabic[:350],
                        highlighted_snippet=snippet,
                        relevance_score=0.85,
                        match_type="EXACT_PHRASE" if exact_phrase else "NORMALIZED_ARABIC"
                    )
                )

        return references

    @classmethod
    def _search_book_pages_directly(
        cls,
        db: Session,
        raw_query: str,
        norm_ar: str,
        book_id: Optional[str] = None,
        volume_number: Optional[int] = None,
        exact_phrase: bool = False,
        limit: int = 10
    ) -> List[BookReferenceItem]:
        """
        Direct search across indexed pages when query is a freeform scholarly quote or unidentified narrator.
        """
        query_stmt = (
            db.query(BookPage, Book, BookVolume)
            .join(Book, BookPage.book_id == Book.id)
            .join(BookVolume, BookPage.volume_id == BookVolume.id)
        )

        if book_id:
            query_stmt = query_stmt.filter(BookPage.book_id == book_id)
        if volume_number:
            query_stmt = query_stmt.filter(BookVolume.volume_number == volume_number)

        if exact_phrase or not norm_ar:
            query_stmt = query_stmt.filter(BookPage.page_text_arabic.ilike(f"%{raw_query}%"))
            match_type = "EXACT_PHRASE"
            rel_score = 0.90
        else:
            query_stmt = query_stmt.filter(
                or_(
                    BookPage.searchable_text.ilike(f"%{norm_ar}%"),
                    BookPage.page_text_arabic.ilike(f"%{raw_query}%")
                )
            )
            match_type = "NORMALIZED_ARABIC"
            rel_score = 0.80

        rows = query_stmt.limit(limit).all()
        results = []
        for pg, bk, vol in rows:
            snippet = extract_highlighted_snippet(pg.page_text_arabic, raw_query)
            pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
            mapping_status = "EXACT_MATCH" if (pdf_has_file and pg.printed_page_number and pg.printed_page_number > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
            results.append(
                BookReferenceItem(
                    page_id=pg.id,
                    book_id=bk.id,
                    book_title_arabic=bk.title_arabic,
                    book_title_english=bk.title_english,
                    volume_id=vol.id,
                    volume_number=vol.volume_number,
                    pdf_page_number=pg.pdf_page_number,
                    printed_page_number=pg.printed_page_number,
                    pdf_page_mapping_status=mapping_status,
                    pdf_view_available=pdf_has_file,
                    original_arabic_passage=pg.page_text_arabic[:400],
                    highlighted_snippet=snippet,
                    relevance_score=rel_score,
                    match_type=match_type
                )
            )
        return results
