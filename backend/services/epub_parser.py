"""
Shamela & Classical Arabic EPUB Parser module.
Provides header-vs-body separation, printed page tracking, and verbatim narrator entry extraction.
"""

from typing import List, Optional, Tuple

from backend.services.epub_service import (
    EpubExtractionReport,
    EpubMetadata,
    EpubNarratorEntry,
    EpubPageData,
    EpubService,
    clean_html_to_arabic_text,
    verify_verbatim_in_source,
)


def parse_epub_entries(
    epub_bytes: bytes,
    book_title: Optional[str] = None,
    volume: str = "1",
) -> Tuple[EpubExtractionReport, List[EpubNarratorEntry], int]:
    """
    Parses an Arabic EPUB byte stream into an extraction report and verbatim narrator entries
    with separate `heading_display`/`header_display` and `body_display` fields.
    """
    report = EpubService.validate_and_extract_epub(epub_bytes, manual_title=book_title)
    if report.status != "ACCEPTED":
        return report, [], 0
    resolved_title = (book_title or report.metadata.title or "Untitled Rijal Book").strip()
    entries, rejected = EpubService.extract_narrator_entries(
        report=report,
        book_title=resolved_title,
        volume=volume,
    )
    return report, entries, rejected


__all__ = [
    "EpubExtractionReport",
    "EpubMetadata",
    "EpubNarratorEntry",
    "EpubPageData",
    "EpubService",
    "clean_html_to_arabic_text",
    "parse_epub_entries",
    "verify_verbatim_in_source",
]
