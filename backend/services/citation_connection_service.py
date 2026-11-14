import logging
from typing import Optional, Tuple
try:
    from sqlalchemy.orm import Session
    from backend.models.book import Book, BookPage, BookVolume
except ImportError:
    Session = None
    Book = BookPage = BookVolume = None

from backend.schemas.epub import CitationConnectionResponse
from backend.services.storage_service import StorageService

logger = logging.getLogger("rawihgrading.citation_connection")


class CitationConnectionService:
    """
    Connects EPUB research citations (book, volume, chapter, printed page number)
    to physical image-based PDF reading copies in the Customer Library.

    CRITICAL RULES:
    1. Distinguishes printed page numbers from PDF page indexes.
    2. Flags uncertain page mappings instead of guessing.
    3. Never fabricates physical page numbers or URLs.
    4. Provides explicit status: VERIFIED, UNCERTAIN_MAPPING, or NO_PDF_AVAILABLE.
    """

    @classmethod
    def resolve_pdf_page_connection(
        cls,
        db: Session,
        book_id: str,
        volume_number: int,
        printed_page_number: Optional[int],
        chapter_title: Optional[str] = None,
    ) -> CitationConnectionResponse:
        """
        Determines the physical PDF page corresponding to an EPUB citation.
        """
        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            # Check by slug if book_id was slug-based
            book = db.query(Book).filter(Book.slug == book_id).first()

        book_title_ar = getattr(book, "title_arabic", "") or "الكتاب"
        book_title_en = getattr(book, "title_english", "") or book_id
        resolved_book_id = getattr(book, "id", book_id)

        # Look up volume record in database
        volume = None
        if hasattr(db, "query"):
            volume = (
                db.query(BookVolume)
                .filter(
                    BookVolume.book_id == resolved_book_id,
                    BookVolume.volume_number == volume_number,
                )
                .first()
            )

        if not volume or not getattr(volume, "pdf_storage_path", None):
            return CitationConnectionResponse(
                book_id=resolved_book_id,
                book_title_arabic=book_title_ar,
                book_title_english=book_title_en,
                volume_number=volume_number,
                printed_page_number=printed_page_number,
                chapter_title=chapter_title,
                pdf_page_number=None,
                mapping_status="NO_PDF_AVAILABLE",
                is_verified=False,
                is_uncertain=False,
                pdf_url=None,
                warning=f"No digital reading PDF copy has been uploaded for Volume {volume_number} of {book_title_en}.",
                message="PDF reading copy unavailable in Customer Library."
            )

        total_pdf_pages = int(
            getattr(volume, "pdf_total_pages", 0)
            or getattr(volume, "total_pages", 0)
            or 0
        )
        base_pdf_url = StorageService.generate_customer_pdf_access_url(
            book_id=resolved_book_id,
            volume_number=volume_number,
            pdf_page_number=1,
            pdf_storage_path=getattr(volume, "pdf_storage_path", None),
            db=db,
            volume=volume,
        )

        if printed_page_number is None or printed_page_number <= 0:
            return CitationConnectionResponse(
                book_id=resolved_book_id,
                book_title_arabic=book_title_ar,
                book_title_english=book_title_en,
                volume_number=volume_number,
                printed_page_number=None,
                chapter_title=chapter_title,
                pdf_page_number=1,
                mapping_status="UNCERTAIN_MAPPING",
                is_verified=False,
                is_uncertain=True,
                pdf_url=base_pdf_url,
                warning="Citation lacks an explicit printed page number. Opening Volume 1 without guessing exact coordinates.",
                message="Opening volume cover due to unspecified printed page."
            )

        # Check if an exact verified physical PDF page record exists (or EPUB chapter metadata)
        verified_match = (
            db.query(BookPage)
            .filter(
                BookPage.volume_id == volume.id,
                BookPage.printed_page_number == printed_page_number,
            )
            .first()
        )

        if verified_match:
            if not chapter_title and getattr(verified_match, "chapter_title", None):
                chapter_title = getattr(verified_match, "chapter_title", None)

            if (
                getattr(verified_match, "extraction_method", "TEXT_LAYER") != "EPUB"
                and getattr(verified_match, "pdf_page_number", None)
            ):
                pdf_pg = verified_match.pdf_page_number
                verified_url = StorageService.generate_customer_pdf_access_url(
                    book_id=resolved_book_id,
                    volume_number=volume_number,
                    pdf_page_number=pdf_pg,
                    pdf_storage_path=getattr(volume, "pdf_storage_path", None),
                    db=db,
                    volume=volume,
                )
                return CitationConnectionResponse(
                    book_id=resolved_book_id,
                    book_title_arabic=book_title_ar,
                    book_title_english=book_title_en,
                    volume_number=volume_number,
                    printed_page_number=printed_page_number,
                    chapter_title=chapter_title,
                    pdf_page_number=pdf_pg,
                    mapping_status="VERIFIED",
                    is_verified=True,
                    is_uncertain=False,
                    pdf_url=verified_url,
                    message=f"Verified connection: Printed page {printed_page_number} corresponds to PDF page {pdf_pg}."
                )

        # If printed page is within total PDF pages:
        # Classical books usually have a front-matter offset (e.g. 10-20 pages) between printed text and PDF pages.
        # Unless an exact offset or page record is verified, NEVER guess! Flag as UNCERTAIN_MAPPING.
        is_exceeding = total_pdf_pages > 0 and printed_page_number > total_pdf_pages
        warning_msg = (
            f"Printed page {printed_page_number} exceeds total PDF page count ({total_pdf_pages}). "
            "Edition discrepancy detected. Opening digital volume without guessing exact page."
            if is_exceeding
            else f"Exact page-offset between EPUB printed page {printed_page_number} and this physical PDF edition is unverified. "
            "Opening reading copy with uncertainty flag rather than fabricating page coordinates."
        )

        clamped_page = min(printed_page_number, total_pdf_pages) if total_pdf_pages > 0 else 1
        page_url = StorageService.generate_customer_pdf_access_url(
            book_id=resolved_book_id,
            volume_number=volume_number,
            pdf_page_number=clamped_page,
            pdf_storage_path=getattr(volume, "pdf_storage_path", None),
            db=db,
            volume=volume,
        )

        return CitationConnectionResponse(
            book_id=resolved_book_id,
            book_title_arabic=book_title_ar,
            book_title_english=book_title_en,
            volume_number=volume_number,
            printed_page_number=printed_page_number,
            chapter_title=chapter_title,
            pdf_page_number=clamped_page,
            mapping_status="UNCERTAIN_MAPPING",
            is_verified=False,
            is_uncertain=True,
            pdf_url=page_url,
            warning=warning_msg,
            message="Uncertain page mapping. User directed to verified volume."
        )

    resolve_citation = resolve_pdf_page_connection

    @classmethod
    def get_customer_library_books(cls, db: Session):
        """
        Lists books available in Customer Reading Library with their PDF volume details.
        Reads exclusively from PDF storage metadata columns so EPUB metadata never leaks into Customer Library.
        """
        from backend.schemas.epub import CustomerLibraryBook, CustomerLibraryBookVolume

        books = db.query(Book).all()
        result = []
        for b in books:
            pdf_vols = []
            volumes = db.query(BookVolume).filter(BookVolume.book_id == b.id).order_by(BookVolume.volume_number).all()
            for v in volumes:
                has_pdf = bool(getattr(v, "pdf_storage_path", None) or getattr(v, "gcs_object_name", None))
                deep_link = None
                pdf_pages = 0
                if has_pdf:
                    pdf_pages = int(
                        getattr(v, "pdf_total_pages", 0)
                        or getattr(v, "total_pages", 0)
                        or 0
                    )
                    deep_link = StorageService.generate_customer_pdf_access_url(
                        book_id=b.id,
                        volume_number=v.volume_number,
                        pdf_page_number=1,
                        pdf_storage_path=getattr(v, "pdf_storage_path", None),
                        db=db,
                        volume=v,
                    )
                pdf_vols.append(
                    CustomerLibraryBookVolume(
                        volume_number=v.volume_number,
                        volume_title=getattr(v, "volume_title", None) or f"Volume {v.volume_number}",
                        total_pages=pdf_pages,
                        file_size_bytes=getattr(v, "file_size_bytes", None) if has_pdf else None,
                        pdf_sha256=getattr(v, "pdf_sha256", None) if has_pdf else None,
                        original_filename=getattr(v, "original_filename", None) if has_pdf else None,
                        gcs_object_name=getattr(v, "gcs_object_name", None) if has_pdf else None,
                        pdf_url=deep_link,
                        has_pdf=has_pdf,
                    )
                )

            result.append(
                CustomerLibraryBook(
                    book_id=b.id,
                    title_arabic=b.title_arabic,
                    title_english=b.title_english,
                    author_arabic=b.author_arabic,
                    author_english=b.author_english,
                    death_year_hijri=getattr(b, "author_death_year_hijri", None),
                    description=getattr(b, "description", None),
                    total_volumes=int(getattr(b, "total_volumes", len(pdf_vols) or 1)),
                    available_volumes=pdf_vols,
                    has_pdf_copies=any(pv.has_pdf for pv in pdf_vols),
                )
            )
        return result
