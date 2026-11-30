"""
Low-memory, deterministic streaming multi-volume EPUB & optional PDF background worker
for RawihGrading (Render 512 MB RAM & Neon PostgreSQL safe).

Design Guarantees:
- 100% deterministic parsing (zero LLM / Gemini calls).
- Opens a brand-new SQLAlchemy session (`create_worker_session()` / `SessionLocal()`)
  inside the worker; NEVER reuses FastAPI's request-scoped session.
- Streams EPUB chapters directly from disk via `zipfile.ZipFile` in OPF spine order,
  parsing ONE XHTML file at a time with `BeautifulSoup` (`lxml` / `html.parser`) and
  immediately calling `soup.decompose()` after each chapter.
- Detects Turath.io & Shamela multi-volume/page markers (`1/245`, `(2/110)`, `ج 3 ص 45`,
  `الجزء الرابع`, `<span class="PageNumber">...</span>`, and TOC/spine volume headings),
  auto-upserting `book_volumes` records per detected volume with PDF fields kept `NULL`
  when no PDF was uploaded.
- Accumulates `book_pages` and `narrator_refs` in 250-row batches, bulk-inserts, updates
  `index_jobs` progress, calls `db.commit()` + `db.expunge_all()`, clears batches, and
  invokes `gc.collect()` every 25 chapters.
- Always closes the DB session and deletes temporary files in `/tmp/` inside `finally`.
"""
from __future__ import annotations

import gc
import hashlib
import html as html_lib
import json
import logging
import os
import re
import unicodedata
import urllib.parse
import uuid
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from bs4 import BeautifulSoup
    _HAS_BS4 = True
except ImportError:
    BeautifulSoup = None  # type: ignore
    _HAS_BS4 = False

try:
    import lxml  # noqa: F401
    _BS4_PARSER = "lxml"
except ImportError:
    _BS4_PARSER = "html.parser"

from backend.database import create_worker_session
try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.index_job import IndexJob
    from backend.models.narrator_ref import NarratorRef
except ImportError:
    Book = BookPage = BookVolume = IndexJob = NarratorRef = None  # type: ignore
from backend.services.arabic_normalizer import normalize_arabic
from backend.services.epub_service import (
    INVISIBLE_CHARS_REGEX,
    NUMBERED_ENTRY_HEADING_REGEX,
    STRICT_PRINTED_PAGE_MARKER_REGEX,
    clean_html_to_arabic_text,
    collapse_whitespace,
    parse_page_number_to_int,
    verify_verbatim_in_source,
)
from backend.services.storage_service import StorageService

logger = logging.getLogger("rawihgrading.streaming_epub_worker")

# Memory & batching guardrails tuned for Render 512 MB RAM
BATCH_SIZE = 250
GC_EVERY_N_CHAPTERS = 25
MAX_CHAPTER_BYTES = 20 * 1024 * 1024  # 20 MB per XHTML member (zip-bomb guard)
MAX_VALID_VOLUME_NUMBER = 200
MAX_VALID_PAGE_NUMBER = 20000

# Digit translation table: Arabic-Indic + Extended Arabic-Indic -> ASCII
_DIGIT_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Arabic ordinal volume names (1..40) normalized (tashkeel stripped, alef/ya normalized)
_ARABIC_ORDINAL_MAP: List[Tuple[str, int]] = [
    ("الحادي والاربعون", 41), ("الحادي والاربعين", 41),
    ("الاربعون", 40), ("الاربعين", 40),
    ("التاسع والثلاثون", 39), ("التاسع والثلاثين", 39),
    ("الثامن والثلاثون", 38), ("الثامن والثلاثين", 38),
    ("السابع والثلاثون", 37), ("السابع والثلاثين", 37),
    ("السادس والثلاثون", 36), ("السادس والثلاثين", 36),
    ("الخامس والثلاثون", 35), ("الخامس والثلاثين", 35),
    ("الرابع والثلاثون", 34), ("الرابع والثلاثين", 34),
    ("الثالث والثلاثون", 33), ("الثالث والثلاثين", 33),
    ("الثاني والثلاثون", 32), ("الثاني والثلاثين", 32),
    ("الحادي والثلاثون", 31), ("الحادي والثلاثين", 31),
    ("الثلاثون", 30), ("الثلاثين", 30),
    ("التاسع والعشرون", 29), ("التاسع والعشرين", 29),
    ("الثامن والعشرون", 28), ("الثامن والعشرين", 28),
    ("السابع والعشرون", 27), ("السابع والعشرين", 27),
    ("السادس والعشرون", 26), ("السادس والعشرين", 26),
    ("الخامس والعشرون", 25), ("الخامس والعشرين", 25),
    ("الرابع والعشرون", 24), ("الرابع والعشرين", 24),
    ("الثالث والعشرون", 23), ("الثالث والعشرين", 23),
    ("الثاني والعشرون", 22), ("الثاني والعشرين", 22),
    ("الحادي والعشرون", 21), ("الحادي والعشرين", 21),
    ("العشرون", 20), ("العشرين", 20),
    ("التاسع عشر", 19), ("تاسع عشر", 19),
    ("الثامن عشر", 18), ("ثامن عشر", 18),
    ("السابع عشر", 17), ("سابع عشر", 17),
    ("السادس عشر", 16), ("سادس عشر", 16),
    ("الخامس عشر", 15), ("خامس عشر", 15),
    ("الرابع عشر", 14), ("رابع عشر", 14),
    ("الثالث عشر", 13), ("ثالث عشر", 13),
    ("الثاني عشر", 12), ("ثاني عشر", 12),
    ("الحادي عشر", 11), ("حادي عشر", 11),
    ("العاشر", 10),
    ("التاسع", 9),
    ("الثامن", 8),
    ("السابع", 7),
    ("السادس", 6),
    ("الخامس", 5),
    ("الرابع", 4),
    ("الثالث", 3),
    ("الثاني", 2),
    ("الاول", 1), ("الاولي", 1),
]

# ---------------------------------------------------------------------------
# Deterministic Turath.io & Shamela Volume / Page Regex Patterns
# ---------------------------------------------------------------------------
# 1. Shamela explicit volume + page: "ج 3 ص 45", "[ج 3 / ص 45]", "(ج: ٣ ص: ١١٠)", "الجزء 2 صفحة 14"
_SHAMELA_VOL_PAGE_RE = re.compile(
    r"(?:[\[\(]\s*)?"
    r"(?:ج|الجزء|المجلد|مجلد)\s*[:\.\-]?\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,3})"
    r"\s*[/\-،,:]*\s*"
    r"(?:ص|صفحة|صفحه)\s*[:\.\-]?\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,5})"
    r"(?:\s*[\]\)])?",
    re.IGNORECASE,
)

# 2. Combined vol/page marker inside PageNumber spans, headings, brackets, or standalone lines:
#    e.g., "1/245", "(2/110)", "[3/45]", "١٢ / ٣٤٥"
_COMBINED_VOL_PAGE_RE = re.compile(
    r"(?:^|[\s\[\(])"
    r"([0-9\u0660-\u0669\u06F0-\u06F9]{1,3})\s*/\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,5})"
    r"(?=$|[\s\]\)،,:;])"
)

# 3. Bracketed or standalone combined vol/page in body lines (strict so fractions/dates are ignored):
#    e.g., "(2/110)", "[1/245]", or a standalone line "3/45"
_STRICT_BODY_VOL_PAGE_RE = re.compile(
    r"(?:[\[\(]\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,3})\s*/\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,5})\s*[\]\)]"
    r"|^\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,3})\s*/\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,5})\s*$)"
)

# 4. Numeric volume header: "الجزء 4", "المجلد 12", "ج 3", "Volume 5", "Vol. 5"
_NUMERIC_VOLUME_HEADING_RE = re.compile(
    r"(?:(?:^|[\s\[\(])(?:الجزء|جزء|المجلد|مجلد|ج)\s*[:\.\-]?\s*([0-9\u0660-\u0669\u06F0-\u06F9]{1,3})(?=$|[\s\]\)،,:;\-])"
    r"|(?:^|\b)(?:volume|vol\.?)\s*[:\.\-]?\s*([0-9]{1,3})\b)",
    re.IGNORECASE,
)

# 5. Arabic ordinal volume header prefix
_ORDINAL_VOLUME_PREFIX_RE = re.compile(
    r"(?:الجزء|جزء|المجلد|مجلد)\s+([^\n\r\[\]\(\):\-–—]{2,40})"
)

# 6. Page-only number inside a dedicated PageNumber element
_SPAN_PAGE_ONLY_RE = re.compile(
    r"(?:ص(?:فحة)?\s*[:\.]?\s*)?([0-9\u0660-\u0669\u06F0-\u06F9]{1,5})"
)

# 7. Arabic character range detector
_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def _to_ascii_int(raw: Optional[str]) -> Optional[int]:
    if not raw:
        return None
    translated = str(raw).translate(_DIGIT_TRANS).strip()
    digits = "".join(ch for ch in translated if ch.isdigit())
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def _is_valid_vol(val: Optional[int]) -> bool:
    return val is not None and 1 <= val <= MAX_VALID_VOLUME_NUMBER


def _is_valid_page(val: Optional[int]) -> bool:
    return val is not None and 1 <= val <= MAX_VALID_PAGE_NUMBER


def detect_arabic_ordinal_volume(text: str) -> Optional[int]:
    """
    Deterministically parses Arabic ordinal volume phrases such as
    'الجزء الرابع', 'المجلد الخامس والعشرون', 'الجزء الحادي عشر'.
    """
    if not text:
        return None
    norm = normalize_arabic(text)
    if not norm:
        return None
    for match in _ORDINAL_VOLUME_PREFIX_RE.finditer(norm):
        tail = match.group(1).strip()
        for phrase, vol_num in _ARABIC_ORDINAL_MAP:
            if tail == phrase or tail.startswith(phrase + " ") or (" " + phrase + " ") in (" " + tail + " "):
                return vol_num
    return None


def detect_volume_and_page_marker(
    text: str,
    is_page_span: bool = False,
    is_heading: bool = False,
) -> Tuple[Optional[int], Optional[int]]:
    """
    Deterministically extracts (volume_number, page_number) from a Turath/Shamela
    HTML span, heading, TOC label, or standalone body marker line.
    Returns (None, None) when no unambiguous marker is found.
    """
    if not text:
        return None, None
    cleaned = collapse_whitespace(INVISIBLE_CHARS_REGEX.sub("", text))
    if not cleaned:
        return None, None
    # Convert Arabic-Indic (٠-٩) and Extended Arabic-Indic (۰-۹) digits to Western (0-9) BEFORE matching
    cleaned = cleaned.translate(_DIGIT_TRANS)

    # 1. Explicit Shamela "ج 3 ص 45" / "الجزء 3 صفحة 45"
    m_shamela = _SHAMELA_VOL_PAGE_RE.search(cleaned)
    if m_shamela:
        vol = _to_ascii_int(m_shamela.group(1))
        page = _to_ascii_int(m_shamela.group(2))
        if _is_valid_vol(vol) and _is_valid_page(page):
            return vol, page

    # 2. Combined "vol/page" marker (e.g., "1/245", "(2/110)")
    if is_page_span or is_heading:
        m_comb = _COMBINED_VOL_PAGE_RE.search(cleaned)
        if m_comb:
            vol = _to_ascii_int(m_comb.group(1))
            page = _to_ascii_int(m_comb.group(2))
            if _is_valid_vol(vol) and _is_valid_page(page):
                return vol, page
    else:
        m_body_comb = _STRICT_BODY_VOL_PAGE_RE.search(cleaned)
        if m_body_comb:
            v_raw = m_body_comb.group(1) or m_body_comb.group(3)
            p_raw = m_body_comb.group(2) or m_body_comb.group(4)
            vol = _to_ascii_int(v_raw)
            page = _to_ascii_int(p_raw)
            if _is_valid_vol(vol) and _is_valid_page(page):
                return vol, page

    # 3. Volume heading ("الجزء الرابع", "الجزء 4", "المجلد 12", "Volume 3")
    if is_heading or is_page_span or len(cleaned) <= 80:
        ord_vol = detect_arabic_ordinal_volume(cleaned)
        if _is_valid_vol(ord_vol):
            # Also check if a page number appears on the same line
            m_pg = STRICT_PRINTED_PAGE_MARKER_REGEX.search(cleaned)
            pg = _to_ascii_int(m_pg.group(1) or m_pg.group(2)) if m_pg else None
            return ord_vol, (pg if _is_valid_page(pg) else None)

        m_num_vol = _NUMERIC_VOLUME_HEADING_RE.search(cleaned)
        if m_num_vol:
            vol = _to_ascii_int(m_num_vol.group(1) or m_num_vol.group(2))
            if _is_valid_vol(vol):
                m_pg = STRICT_PRINTED_PAGE_MARKER_REGEX.search(cleaned)
                pg = _to_ascii_int(m_pg.group(1) or m_pg.group(2)) if m_pg else None
                return vol, (pg if _is_valid_page(pg) else None)

    # 4. Page-only marker inside dedicated PageNumber span or strict [ص: 123]
    if is_page_span:
        m_span_pg = _SPAN_PAGE_ONLY_RE.search(cleaned)
        if m_span_pg:
            pg = _to_ascii_int(m_span_pg.group(1))
            if _is_valid_page(pg):
                return None, pg
    else:
        m_strict_pg = STRICT_PRINTED_PAGE_MARKER_REGEX.search(cleaned)
        if m_strict_pg:
            pg = _to_ascii_int(m_strict_pg.group(1) or m_strict_pg.group(2))
            if _is_valid_page(pg):
                return None, pg

    return None, None


# ---------------------------------------------------------------------------
# Structured Progress Envelope stored inside existing `index_jobs.processing_log`
# ---------------------------------------------------------------------------

def build_progress_payload(
    *,
    job_type: str = "unified_admin_upload",
    is_multi_volume: bool = False,
    volumes_detected: int = 0,
    detected_volumes: Optional[List[int]] = None,
    current_volume: Optional[int] = None,
    chapters_processed: int = 0,
    total_chapters: int = 0,
    pages_indexed: int = 0,
    entries_indexed: int = 0,
    has_epub: bool = False,
    has_pdf: bool = False,
    pdf_status: Optional[str] = None,
    epub_storage_uri: Optional[str] = None,
    pdf_storage_uri: Optional[str] = None,
    message: str = "",
) -> str:
    payload = {
        "job_type": job_type,
        "is_multi_volume": bool(is_multi_volume),
        "volumes_detected": int(volumes_detected),
        "detected_volumes": sorted({int(v) for v in (detected_volumes or [])}),
        "current_volume": current_volume,
        "chapters_processed": int(chapters_processed),
        "total_chapters": int(total_chapters),
        "pages_indexed": int(pages_indexed),
        "entries_indexed": int(entries_indexed),
        "has_epub": bool(has_epub),
        "has_pdf": bool(has_pdf),
        "pdf_status": pdf_status,
        "epub_storage_uri": epub_storage_uri,
        "pdf_storage_uri": pdf_storage_uri,
        "message": message,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    return json.dumps(payload, ensure_ascii=False)


def parse_progress_payload(raw_log: Optional[str]) -> Dict[str, Any]:
    if not raw_log:
        return {}
    stripped = raw_log.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def serialize_job_status(job: IndexJob) -> Dict[str, Any]:
    """
    Converts an `IndexJob` ORM row into the canonical JSON response returned by
    `GET /api/v1/admin/jobs/{job_id}`. Works seamlessly for both new streaming EPUB
    jobs and legacy PDF indexing jobs.
    """
    meta = parse_progress_payload(getattr(job, "processing_log", None))
    status_val = str(getattr(job, "status", "queued") or "queued")
    total_chapters = int(meta.get("total_chapters", getattr(job, "total_pages_detected", 0) or 0))
    chapters_processed = int(meta.get("chapters_processed", 0))
    pages_indexed = int(meta.get("pages_indexed", getattr(job, "pages_processed", 0) or 0))
    entries_indexed = int(meta.get("entries_indexed", getattr(job, "statements_extracted", 0) or 0))
    detected_volumes = meta.get("detected_volumes") or []
    volumes_detected = int(meta.get("volumes_detected", len(detected_volumes) if detected_volumes else (1 if job.volume_id else 0)))

    if status_val == "completed":
        progress_pct = 100
    elif total_chapters > 0:
        progress_pct = min(99, int(round((chapters_processed / total_chapters) * 100)))
    elif status_val == "processing":
        progress_pct = 5
    else:
        progress_pct = 0

    return {
        "job_id": job.id,
        "id": job.id,
        "book_id": job.book_id,
        "volume_id": job.volume_id,
        "status": status_val,
        "is_multi_volume": bool(meta.get("is_multi_volume", False)),
        "volumes_detected": volumes_detected,
        "detected_volumes": detected_volumes,
        "current_volume": meta.get("current_volume"),
        "chapters_processed": chapters_processed,
        "total_chapters": total_chapters,
        "pages_indexed": pages_indexed,
        "entries_indexed": entries_indexed,
        "has_epub": bool(meta.get("has_epub", False)),
        "has_pdf": bool(meta.get("has_pdf", False)),
        "pdf_status": meta.get("pdf_status"),
        "epub_storage_uri": meta.get("epub_storage_uri"),
        "pdf_storage_uri": meta.get("pdf_storage_uri"),
        "progress_percent": progress_pct,
        "message": meta.get("message") or "",
        "error_message": getattr(job, "error_log", None),
        "error_log": getattr(job, "error_log", None),
        "started_at": getattr(job, "started_at", None),
        "completed_at": getattr(job, "completed_at", None),
        "created_at": getattr(job, "created_at", None),
        "updated_at": getattr(job, "updated_at", None),
    }


# ---------------------------------------------------------------------------
# EPUB Container / OPF / TOC Helpers (ZipFile disk streaming)
# ---------------------------------------------------------------------------

def _normalize_zip_path(path: str) -> str:
    parts: List[str] = []
    for part in (path or "").replace("\\", "/").split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "/".join(parts)


def _find_opf_path(zf: zipfile.ZipFile) -> Optional[str]:
    names = zf.namelist()
    if "META-INF/container.xml" in names:
        try:
            root = ET.fromstring(zf.read("META-INF/container.xml"))
            for elem in root.iter():
                if elem.tag.lower().endswith("rootfile"):
                    full_path = elem.attrib.get("full-path")
                    if full_path:
                        return _normalize_zip_path(full_path)
        except Exception as exc:
            logger.warning("Failed parsing META-INF/container.xml: %s", exc)
    # Fallback: locate first .opf file in archive
    for name in names:
        if name.lower().endswith(".opf"):
            return name
    return None


def _parse_opf_spine_and_toc(zf: zipfile.ZipFile, opf_path: str) -> Tuple[List[str], Dict[str, str]]:
    """
    Parses the OPF manifest & spine into ordered zip member paths, plus extracts
    optional TOC (toc.ncx / nav.xhtml) href -> label mapping for deterministic
    volume heading detection across spine items.
    """
    opf_dir = ""
    if "/" in opf_path:
        opf_dir = opf_path.rsplit("/", 1)[0] + "/"

    opf_xml = zf.read(opf_path).decode("utf-8", errors="replace")
    manifest: Dict[str, str] = {}
    spine_ids: List[str] = []
    ncx_href: Optional[str] = None
    nav_href: Optional[str] = None

    try:
        root = ET.fromstring(opf_xml)
        for elem in root.iter():
            tag_lower = elem.tag.lower()
            if tag_lower.endswith("item") and "id" in elem.attrib and "href" in elem.attrib:
                item_id = elem.attrib["id"]
                href = elem.attrib["href"]
                media_type = (elem.attrib.get("media-type") or "").lower()
                props = (elem.attrib.get("properties") or "").lower()
                if "nav" in props.split():
                    nav_href = href
                if "dtbncx" in media_type or href.lower().endswith(".ncx"):
                    ncx_href = href
                if "xhtml" in media_type or "html" in media_type or "xml" in media_type:
                    manifest[item_id] = href
            elif tag_lower.endswith("itemref") and "idref" in elem.attrib:
                spine_ids.append(elem.attrib["idref"])
    except Exception as exc:
        logger.warning("OPF XML parse fallback activated: %s", exc)
        for m in re.finditer(r'<item\b[^>]*id=["\']([^"\']+)["\'][^>]*href=["\']([^"\']+)["\']', opf_xml, re.IGNORECASE):
            manifest[m.group(1)] = m.group(2)
        for m in re.finditer(r'<itemref\b[^>]*idref=["\']([^"\']+)["\']', opf_xml, re.IGNORECASE):
            spine_ids.append(m.group(1))

    def _resolve_href(raw_href: str) -> str:
        clean_href = urllib.parse.unquote(raw_href.split("#", 1)[0])
        full = (opf_dir + clean_href) if (opf_dir and not clean_href.startswith("/")) else clean_href
        return _normalize_zip_path(full)

    spine_files: List[str] = []
    for idref in spine_ids:
        if idref in manifest:
            spine_files.append(_resolve_href(manifest[idref]))
    if not spine_files:
        for raw_href in sorted(manifest.values()):
            spine_files.append(_resolve_href(raw_href))

    # Build lightweight href -> TOC label map (only storing volume-relevant headings to keep RAM tiny)
    toc_map: Dict[str, str] = {}
    zip_names = set(zf.namelist())

    if ncx_href:
        ncx_path = _resolve_href(ncx_href)
        if ncx_path in zip_names:
            try:
                ncx_dir = (ncx_path.rsplit("/", 1)[0] + "/") if "/" in ncx_path else ""
                ncx_root = ET.fromstring(zf.read(ncx_path))
                for nav_point in ncx_root.iter():
                    if nav_point.tag.lower().endswith("navpoint"):
                        label_text = ""
                        src_href = ""
                        for child in nav_point:
                            ct = child.tag.lower()
                            if ct.endswith("navlabel"):
                                label_text = "".join(child.itertext()).strip()
                            elif ct.endswith("content"):
                                src_href = child.attrib.get("src", "")
                        if label_text and src_href:
                            clean_src = urllib.parse.unquote(src_href.split("#", 1)[0])
                            resolved_src = _normalize_zip_path((ncx_dir + clean_src) if (ncx_dir and not clean_src.startswith("/")) else clean_src)
                            vol_hit, _ = detect_volume_and_page_marker(label_text, is_heading=True)
                            if vol_hit is not None and resolved_src not in toc_map:
                                toc_map[resolved_src] = label_text[:200]
            except Exception as exc:
                logger.debug("TOC NCX parse skipped: %s", exc)

    if nav_href and not toc_map:
        nav_path = _resolve_href(nav_href)
        if nav_path in zip_names:
            try:
                nav_dir = (nav_path.rsplit("/", 1)[0] + "/") if "/" in nav_path else ""
                nav_html = zf.read(nav_path).decode("utf-8", errors="replace")
                for m in re.finditer(r'<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', nav_html, re.IGNORECASE | re.DOTALL):
                    raw_href = urllib.parse.unquote(m.group(1).split("#", 1)[0])
                    label_text = collapse_whitespace(re.sub(r"<[^>]+>", " ", html_lib.unescape(m.group(2))))
                    if raw_href and label_text:
                        resolved_src = _normalize_zip_path((nav_dir + raw_href) if (nav_dir and not raw_href.startswith("/")) else raw_href)
                        vol_hit, _ = detect_volume_and_page_marker(label_text, is_heading=True)
                        if vol_hit is not None and resolved_src not in toc_map:
                            toc_map[resolved_src] = label_text[:200]
            except Exception as exc:
                logger.debug("EPUB 3 nav TOC parse skipped: %s", exc)

    return spine_files, toc_map


# ---------------------------------------------------------------------------
# Single-Chapter DOM Streaming Parser (BeautifulSoup + explicit decompose())
# ---------------------------------------------------------------------------

def _is_page_number_tag(tag: Any) -> bool:
    """Identifies Turath.io / Shamela / EPUB3 page-number and compact footer elements."""
    tag_name = (getattr(tag, "name", None) or "").lower()
    if tag_name == "footer":
        txt = tag.get_text(" ", strip=True)
        if txt and len(txt) <= 80:
            return True
    if not hasattr(tag, "attrs") or not tag.attrs:
        return False
    epub_type = str(tag.attrs.get("epub:type") or tag.attrs.get("role") or "").lower()
    if "pagebreak" in epub_type or "doc-pagebreak" in epub_type:
        return True
    classes = tag.attrs.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    for cls in classes:
        cls_l = str(cls).lower()
        if cls_l in (
            "pagenumber",
            "page-number",
            "page_number",
            "pagebreak",
            "page-break",
            "pagenum",
            "pgnum",
            "pageno",
            "page_no",
        ):
            return True
        if "pagenumber" in cls_l or "page-number" in cls_l or "pagebreak" in cls_l:
            return True
        if "footer" in cls_l:
            txt = tag.get_text(" ", strip=True)
            if txt and len(txt) <= 80:
                return True
    tag_id = str(tag.attrs.get("id") or "").lower()
    if re.match(r"^(?:page_?|p-?)[0-9]+$", tag_id):
        return True
    return False


def _apply_volume_and_page_marker(
    cur_vol: int,
    cur_page: Optional[int],
    d_vol: Optional[int],
    d_pg: Optional[int],
    is_multi_volume: bool,
) -> Tuple[int, Optional[int], bool]:
    """
    Deterministically updates (cur_vol, cur_page) from a detected (d_vol, d_pg) marker:
      1. Explicit volume switch (from combined vol/page, footer, or TOC/heading) when is_multi_volume=True.
      2. Automatic fallback: if a valid page-only marker resets to `1` after a higher page (> 10)
         while is_multi_volume=True, automatically increments cur_vol += 1.
      3. Standard page-number update.
    Returns (new_vol, new_page, changed).
    """
    new_vol = cur_vol
    new_page = cur_page
    changed = False

    if is_multi_volume and _is_valid_vol(d_vol) and d_vol != cur_vol:
        new_vol = int(d_vol)  # type: ignore[arg-type]
        new_page = int(d_pg) if _is_valid_page(d_pg) else None
        changed = True
    elif _is_valid_page(d_pg):
        pg_int = int(d_pg)  # type: ignore[arg-type]
        if (
            is_multi_volume
            and d_vol is None
            and pg_int == 1
            and cur_page is not None
            and cur_page > 10
        ):
            new_vol = cur_vol + 1
            new_page = 1
            changed = True
        elif pg_int != cur_page:
            new_page = pg_int
            changed = True

    return new_vol, new_page, changed


def _is_title_class_tag(tag: Any) -> bool:
    if not hasattr(tag, "attrs") or not tag.attrs:
        return False
    classes = tag.attrs.get("class") or []
    if isinstance(classes, str):
        classes = classes.split()
    for cls in classes:
        cls_l = str(cls).lower()
        if any(tok in cls_l for tok in ("title", "heading", "tarjama", "narrator-head", "head")):
            return True
    return False


def _extract_page_span_marker_text(tag: Any) -> str:
    """Combines text and title/data-page/id attributes from a PageNumber/pagebreak tag."""
    parts = [tag.get_text(" ", strip=True)]
    for attr in ("title", "data-page", "data-volume", "aria-label", "id"):
        val = tag.attrs.get(attr)
        if val:
            parts.append(str(val))
    return " ".join(p for p in parts if p).strip()


def parse_chapter_streaming(
    raw_html: str,
    current_volume: int,
    current_page: Optional[int],
    is_multi_volume: bool,
    toc_heading: Optional[str] = None,
    chapter_index: int = 1,
) -> Tuple[List[Dict[str, Any]], int, Optional[int], str]:
    """
    Parses a SINGLE XHTML spine document into page segments with volume/page tracking
    using BeautifulSoup (`lxml` / `html.parser`) and IMMEDIATELY calls `soup.decompose()`
    before returning so DOM trees never accumulate in RAM.

    Returns: (segments, updated_current_volume, updated_current_page, chapter_title)
    Each segment dict has:
      - volume_number: int
      - printed_page_number: Optional[int]
      - chapter_title: str
      - text_arabic: str
      - html_headings: List[str]
    """
    vol = current_volume
    page = current_page

    # 0. Check TOC heading mapped to this spine file (e.g., "الجزء الرابع")
    if toc_heading and is_multi_volume:
        toc_vol, toc_pg = detect_volume_and_page_marker(toc_heading, is_heading=True)
        vol, page, _ = _apply_volume_and_page_marker(vol, page, toc_vol, toc_pg, is_multi_volume)

    segments: List[Dict[str, Any]] = []
    chapter_title = toc_heading or f"Section {chapter_index}"

    if _HAS_BS4 and BeautifulSoup is not None:
        soup = BeautifulSoup(raw_html, _BS4_PARSER)
        try:
            # Strip non-content elements immediately
            for junk in soup.find_all(["script", "style", "noscript", "svg"]):
                junk.decompose()

            # Inspect <title> and primary headings for chapter title & volume switch
            title_tag = soup.find("title")
            if title_tag:
                t_text = collapse_whitespace(INVISIBLE_CHARS_REGEX.sub("", title_tag.get_text(" ", strip=True)))
                if t_text:
                    if not toc_heading and len(t_text) < 200:
                        chapter_title = t_text
                    t_vol, t_pg = detect_volume_and_page_marker(t_text, is_heading=True)
                    vol, page, _ = _apply_volume_and_page_marker(vol, page, t_vol, t_pg, is_multi_volume)

            body = soup.body if soup.body is not None else soup

            # Buffer current segment's lines and detected biography headings
            cur_lines: List[str] = []
            cur_headings: List[str] = []
            cur_heading_set: Set[str] = set()
            seg_vol = vol
            seg_page = page
            found_h1 = False

            def _flush_segment() -> None:
                nonlocal cur_lines, cur_headings, cur_heading_set
                text_out = "\n".join(line for line in cur_lines if line).strip()
                if text_out and _ARABIC_CHAR_RE.search(text_out):
                    segments.append(
                        {
                            "volume_number": seg_vol,
                            "printed_page_number": seg_page,
                            "chapter_title": chapter_title[:255],
                            "text_arabic": text_out,
                            "html_headings": list(cur_headings),
                        }
                    )
                cur_lines = []
                cur_headings = []
                cur_heading_set = set()

            # Walk block/marker elements in exact document order
            # First mark every PageNumber / pagebreak inline span with a deterministic sentinel
            # so we preserve exact segment boundaries even when embedded inside <p> tags.
            marker_counter = 0
            marker_lookup: Dict[str, Tuple[Optional[int], Optional[int]]] = {}
            for el in list(body.find_all(True)):
                if el.parent is None:
                    continue
                if _is_page_number_tag(el):
                    marker_text = _extract_page_span_marker_text(el)
                    m_vol, m_pg = detect_volume_and_page_marker(marker_text, is_page_span=True)
                    if m_vol is not None or m_pg is not None:
                        token = f"__RAWIH_PG_MARKER_{marker_counter}__"
                        marker_counter += 1
                        marker_lookup[token] = (m_vol, m_pg)
                        el.replace_with(f"\n{token}\n")

            # Collect explicit HTML biography headings before linear text extraction
            for h_el in body.find_all(["h1", "h2", "h3", "h4", "span", "p", "div"]):
                tag_name = (h_el.name or "").lower()
                is_h = tag_name in ("h1", "h2", "h3", "h4")
                is_tc = (not is_h) and _is_title_class_tag(h_el)
                if not (is_h or is_tc):
                    continue
                h_text = collapse_whitespace(INVISIBLE_CHARS_REGEX.sub("", h_el.get_text(" ", strip=True)))
                # Strip any injected marker tokens from heading text
                h_text = re.sub(r"__RAWIH_PG_MARKER_\d+__", "", h_text).strip()
                if not h_text or len(h_text) > 220:
                    continue
                if is_h and not found_h1 and _ARABIC_CHAR_RE.search(h_text):
                    chapter_title = h_text[:200]
                    found_h1 = True
                if _ARABIC_CHAR_RE.search(h_text) and h_text not in cur_heading_set:
                    cur_heading_set.add(h_text)
                    cur_headings.append(h_text)

            all_headings_snapshot = list(cur_headings)
            cur_headings = []
            cur_heading_set = set()
            known_heading_set = set(all_headings_snapshot)

            # Extract text with block breaks preserved
            raw_text = body.get_text("\n")
            raw_text = html_lib.unescape(raw_text).replace("\u00A0", " ")
            raw_text = INVISIBLE_CHARS_REGEX.sub("", raw_text)
            raw_text = unicodedata.normalize("NFC", raw_text)

            char_accum = 0
            for raw_line in raw_text.splitlines():
                line = re.sub(r"[ \t]+", " ", raw_line).strip()
                if not line:
                    continue

                # Check if this line is an injected PageNumber / pagebreak / footer marker sentinel
                if line in marker_lookup:
                    m_vol, m_pg = marker_lookup[line]
                    next_vol, next_page, changed = _apply_volume_and_page_marker(
                        vol, page, m_vol, m_pg, is_multi_volume
                    )
                    if changed:
                        if cur_lines:
                            _flush_segment()
                        vol = next_vol
                        page = next_page
                        seg_vol = vol
                        seg_page = page
                        char_accum = 0
                    continue

                # Check for inline/heading volume or page markers in line text
                line_is_heading = line in known_heading_set
                d_vol, d_pg = detect_volume_and_page_marker(line, is_heading=line_is_heading)
                next_vol, next_page, changed = _apply_volume_and_page_marker(
                    vol, page, d_vol, d_pg, is_multi_volume
                )

                if changed:
                    if cur_lines:
                        _flush_segment()
                    vol = next_vol
                    page = next_page
                    seg_vol = vol
                    seg_page = page
                    char_accum = 0

                cur_lines.append(line)
                if line_is_heading and line not in cur_heading_set:
                    cur_heading_set.add(line)
                    cur_headings.append(line)
                char_accum += len(line)

                # Keep segments reasonably sized (~3000 chars) if an entire chapter lacks page markers
                if char_accum >= 3200:
                    _flush_segment()
                    seg_vol = vol
                    seg_page = page
                    char_accum = 0

            if cur_lines:
                _flush_segment()
        finally:
            # Mandatory memory release: explicitly destroy the entire BeautifulSoup DOM tree
            soup.decompose()
            del soup
    else:
        # Pure-stdlib regex/HTML fallback when BeautifulSoup4 is not installed.
        # Preserve epub:type="pagebreak" and PageNumber spans as explicit sentinel lines.
        fallback_markers: Dict[str, Tuple[Optional[int], Optional[int]]] = {}
        fb_counter = [0]

        def _replace_pagebreak_attr(m: re.Match) -> str:
            tag_str = m.group(0)
            attrs_text = " ".join(re.findall(r'(?:title|data-page|data-volume|aria-label|id)=["\']([^"\']+)["\']', tag_str, re.IGNORECASE))
            m_vol, m_pg = detect_volume_and_page_marker(attrs_text, is_page_span=True)
            if m_vol is not None or m_pg is not None:
                tok = f"__RAWIH_PG_MARKER_{fb_counter[0]}__"
                fb_counter[0] += 1
                fallback_markers[tok] = (m_vol, m_pg)
                return f"\n{tok}\n"
            return " "

        def _replace_pagenum_tag(m: re.Match) -> str:
            inner = re.sub(r"<[^>]+>", " ", html_lib.unescape(m.group(1)))
            m_vol, m_pg = detect_volume_and_page_marker(inner, is_page_span=True)
            if m_vol is not None or m_pg is not None:
                tok = f"__RAWIH_PG_MARKER_{fb_counter[0]}__"
                fb_counter[0] += 1
                fallback_markers[tok] = (m_vol, m_pg)
                return f"\n{tok}\n"
            return m.group(0)

        prepped_html = re.sub(
            r'<[^>]+(?:epub:type|role)=["\'][^"\']*pagebreak[^"\']*["\'][^>]*/?>',
            _replace_pagebreak_attr,
            raw_html,
            flags=re.IGNORECASE,
        )
        prepped_html = re.sub(
            r'<span\b[^>]*class=["\'][^"\']*(?:PageNumber|page-number|page_number|pagebreak|pagenum)[^"\']*["\'][^>]*>(.*?)</span>',
            _replace_pagenum_tag,
            prepped_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        prepped_html = re.sub(
            r'<footer\b[^>]*>(.*?)</footer>',
            _replace_pagenum_tag,
            prepped_html,
            flags=re.IGNORECASE | re.DOTALL,
        )

        clean_text = clean_html_to_arabic_text(prepped_html)
        cur_lines = []
        seg_vol = vol
        seg_page = page
        char_accum = 0
        for line in clean_text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line in fallback_markers:
                m_vol, m_pg = fallback_markers[line]
                next_vol, next_page, changed = _apply_volume_and_page_marker(
                    vol, page, m_vol, m_pg, is_multi_volume
                )
                if changed:
                    if cur_lines:
                        txt = "\n".join(cur_lines).strip()
                        if txt and _ARABIC_CHAR_RE.search(txt):
                            segments.append(
                                {
                                    "volume_number": seg_vol,
                                    "printed_page_number": seg_page,
                                    "chapter_title": chapter_title[:255],
                                    "text_arabic": txt,
                                    "html_headings": [],
                                }
                            )
                        cur_lines = []
                    vol = next_vol
                    page = next_page
                    seg_vol = vol
                    seg_page = page
                    char_accum = 0
                continue

            d_vol, d_pg = detect_volume_and_page_marker(line, is_heading=(len(line) <= 120))
            next_vol, next_page, changed = _apply_volume_and_page_marker(
                vol, page, d_vol, d_pg, is_multi_volume
            )
            if changed:
                if cur_lines:
                    txt = "\n".join(cur_lines).strip()
                    if txt and _ARABIC_CHAR_RE.search(txt):
                        segments.append(
                            {
                                "volume_number": seg_vol,
                                "printed_page_number": seg_page,
                                "chapter_title": chapter_title[:255],
                                "text_arabic": txt,
                                "html_headings": [],
                            }
                        )
                    cur_lines = []
                vol = next_vol
                page = next_page
                seg_vol = vol
                seg_page = page
                char_accum = 0
            cur_lines.append(line)
            char_accum += len(line)
            if char_accum >= 3200:
                txt = "\n".join(cur_lines).strip()
                if txt and _ARABIC_CHAR_RE.search(txt):
                    segments.append(
                        {
                            "volume_number": seg_vol,
                            "printed_page_number": seg_page,
                            "chapter_title": chapter_title[:255],
                            "text_arabic": txt,
                            "html_headings": [],
                        }
                    )
                cur_lines = []
                seg_vol = vol
                seg_page = page
                char_accum = 0
        if cur_lines:
            txt = "\n".join(cur_lines).strip()
            if txt and _ARABIC_CHAR_RE.search(txt):
                segments.append(
                    {
                        "volume_number": seg_vol,
                        "printed_page_number": seg_page,
                        "chapter_title": chapter_title[:255],
                        "text_arabic": txt,
                        "html_headings": [],
                    }
                )

    return segments, vol, page, chapter_title


def _extract_segment_narrator_refs(
    *,
    book_title: str,
    edition: Optional[str],
    volume_number: int,
    page_seq_in_vol: int,
    printed_page_number: Optional[int],
    chapter_title: str,
    raw_text: str,
    html_headings: List[str],
    drive_url: Optional[str],
    entry_seq_counter: List[int],
) -> List[NarratorRef]:
    """
    Deterministically extracts verbatim `NarratorRef` rows from a single parsed page segment,
    enforcing the Anti-Hallucination verbatim gate with O(1) memory overhead.
    """
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    if not lines:
        return []

    vol_str = str(volume_number)
    page_str = str(printed_page_number) if printed_page_number is not None else str(page_seq_in_vol)
    html_heading_set = {collapse_whitespace(h) for h in html_headings if h}

    entry_starts: List[Tuple[int, Optional[str], str]] = []
    for idx, line in enumerate(lines):
        m = NUMBERED_ENTRY_HEADING_REGEX.match(line)
        if m and len(line) <= 220:
            entry_num_int = parse_page_number_to_int(m.group(1))
            heading_part = m.group(2).strip()
            if heading_part and _ARABIC_CHAR_RE.search(heading_part):
                entry_starts.append(
                    (idx, str(entry_num_int) if entry_num_int is not None else m.group(1), line)
                )
                continue
        collapsed = collapse_whitespace(line)
        if collapsed in html_heading_set and len(collapsed) <= 220:
            entry_starts.append((idx, None, line))

    results: List[NarratorRef] = []

    def _append_ref(entry_no: Optional[str], heading_disp: str, body_disp: str) -> None:
        h_disp = collapse_whitespace(heading_disp)
        b_disp = body_disp.strip()
        if not h_disp or not b_disp:
            return
        if not verify_verbatim_in_source(h_disp, raw_text):
            return
        h_norm = normalize_arabic(h_disp)
        b_norm = normalize_arabic(b_disp)
        if not h_norm and not b_norm:
            return
        seq_id = entry_seq_counter[0]
        entry_seq_counter[0] += 1
        payload = f"{book_title}|{vol_str}|{page_str}|{entry_no or ''}|{h_norm}|{b_norm[:180]}|{seq_id}"
        ref_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        results.append(
            NarratorRef(
                narrator_id=None,
                book_title=book_title,
                edition=edition,
                volume=vol_str,
                page=page_str,
                entry_no=entry_no,
                drive_url=drive_url,
                heading_display=h_disp,
                heading_norm=h_norm,
                body_display=b_disp,
                body_norm=b_norm,
                ref_hash=ref_hash,
            )
        )

    if entry_starts:
        first_idx = entry_starts[0][0]
        if first_idx > 0:
            preface_lines = lines[:first_idx]
            preface_heading = (
                chapter_title
                if (chapter_title and verify_verbatim_in_source(chapter_title, raw_text))
                else preface_lines[0][:200]
            )
            _append_ref(None, preface_heading, "\n".join(preface_lines))

        for pos, (start_idx, parsed_entry_no, raw_heading_line) in enumerate(entry_starts):
            end_idx = entry_starts[pos + 1][0] if (pos + 1) < len(entry_starts) else len(lines)
            block_lines = lines[start_idx:end_idx]
            body_lines = block_lines[1:] if len(block_lines) > 1 else block_lines
            _append_ref(parsed_entry_no, raw_heading_line, "\n".join(body_lines))
    else:
        heading_choice = (
            chapter_title
            if (chapter_title and verify_verbatim_in_source(chapter_title, raw_text))
            else lines[0][:200]
        )
        _append_ref(None, heading_choice, raw_text)

    return results


def _count_pdf_pages_from_path(pdf_path: str) -> int:
    """Counts PDF pages directly from disk with zero OCR and minimal RAM."""
    try:
        import fitz  # PyMuPDF
        with fitz.open(pdf_path) as doc:
            return max(0, int(len(doc)))
    except Exception:
        # Lightweight byte scan fallback (reads in 256 KB chunks)
        count = 0
        pattern = re.compile(rb"/Type\s*/Page\b")
        overlap = b""
        try:
            with open(pdf_path, "rb") as fh:
                while True:
                    chunk = fh.read(256 * 1024)
                    if not chunk:
                        break
                    window = overlap + chunk
                    count += len(pattern.findall(window))
                    overlap = chunk[-32:]
        except Exception:
            return 0
        return count


def _cleanup_temp_files(*paths: Optional[str]) -> None:
    for path in paths:
        if path and isinstance(path, str):
            try:
                if os.path.exists(path):
                    os.unlink(path)
            except OSError as exc:
                logger.warning("Could not delete temp file '%s': %s", path, exc)


# ---------------------------------------------------------------------------
# Main Synchronous Background Worker (runs in Starlette threadpool)
# ---------------------------------------------------------------------------

def process_admin_upload_job(
    *,
    job_id: str,
    book_id: str,
    is_multi_volume: bool = False,
    volume_number: Optional[int] = None,
    epub_tmp_path: Optional[str] = None,
    epub_original_filename: Optional[str] = None,
    epub_sha256: Optional[str] = None,
    epub_size_bytes: Optional[int] = None,
    pdf_tmp_path: Optional[str] = None,
    pdf_original_filename: Optional[str] = None,
    pdf_sha256: Optional[str] = None,
    pdf_size_bytes: Optional[int] = None,
    session_factory: Any = None,
) -> None:
    """
    Synchronous background worker invoked via FastAPI `BackgroundTasks.add_task(...)`.
    Runs in Starlette's worker threadpool so the async HTTP event loop is NEVER blocked.

    Guarantees:
    - Brand-new SQLAlchemy session created inside worker (`SessionLocal()`).
    - Streaming chapter-by-chapter EPUB indexing with `soup.decompose()`.
    - Deterministic Turath/Shamela multi-volume auto-detection & `book_volumes` upserts.
    - 250-row batched bulk inserts + `db.commit()` + `db.expunge_all()` + periodic `gc.collect()`.
    - Full rollback & failure recording to `index_jobs` on any exception.
    - Unconditional DB close & `/tmp/` file deletion in `finally`.
    """
    db = session_factory() if session_factory is not None else create_worker_session()
    has_epub = bool(epub_tmp_path)
    has_pdf = bool(pdf_tmp_path)

    # Progress trackers (plain Python scalars — safe across db.expunge_all())
    detected_volumes: Set[int] = set()
    volume_id_cache: Dict[int, str] = {}
    volume_page_seq: Dict[int, int] = {}
    volume_chapters_count: Dict[int, int] = {}
    chapters_processed = 0
    total_chapters = 0
    pages_indexed = 0
    entries_indexed = 0
    current_volume = 1 if is_multi_volume else int(volume_number or 1)
    current_page: Optional[int] = None
    epub_storage_uri: Optional[str] = None
    epub_meta_dict: Optional[Dict[str, Any]] = None
    pdf_storage_uri: Optional[str] = None
    pdf_status: Optional[str] = None
    drive_url: Optional[str] = None

    def _update_job_row(
        *,
        status_val: str,
        message: str = "",
        error_msg: Optional[str] = None,
        mark_started: bool = False,
        mark_completed: bool = False,
        first_volume_id: Optional[str] = None,
    ) -> None:
        now_utc = datetime.now(timezone.utc)
        update_fields: Dict[str, Any] = {
            "status": status_val,
            "total_pages_detected": total_chapters if total_chapters > 0 else pages_indexed,
            "pages_processed": pages_indexed,
            "statements_extracted": entries_indexed,
            "processing_log": build_progress_payload(
                job_type="unified_admin_upload",
                is_multi_volume=is_multi_volume,
                volumes_detected=len(detected_volumes),
                detected_volumes=list(detected_volumes),
                current_volume=current_volume,
                chapters_processed=chapters_processed,
                total_chapters=total_chapters,
                pages_indexed=pages_indexed,
                entries_indexed=entries_indexed,
                has_epub=has_epub,
                has_pdf=has_pdf,
                pdf_status=pdf_status,
                epub_storage_uri=epub_storage_uri,
                pdf_storage_uri=pdf_storage_uri,
                message=message,
            ),
        }
        if mark_started:
            update_fields["started_at"] = now_utc
        if mark_completed:
            update_fields["completed_at"] = now_utc
        if error_msg is not None:
            update_fields["error_log"] = error_msg[:4000]
        if first_volume_id is not None:
            update_fields["volume_id"] = first_volume_id
        db.query(IndexJob).filter(IndexJob.id == job_id).update(update_fields, synchronize_session=False)

    def _ensure_volume(vol_num: int, canonical_title: str) -> str:
        """
        Upserts/gets `book_volumes` for `(book_id, vol_num)` on first encounter in this run.
        Sets all PDF columns to NULL when no PDF was uploaded.
        Cleans stale `book_pages` and `narrator_refs` for this volume idempotently.
        """
        if vol_num in volume_id_cache:
            return volume_id_cache[vol_num]

        vol_row = (
            db.query(BookVolume)
            .filter(BookVolume.book_id == book_id, BookVolume.volume_number == vol_num)
            .first()
        )
        if vol_row is None:
            vol_id = str(uuid.uuid4())
            vol_row = BookVolume(
                id=vol_id,
                book_id=book_id,
                volume_number=vol_num,
                volume_title=f"الجزء {vol_num}",
                total_pages=0,
                # Explicitly keep all PDF fields NULL when no PDF was uploaded
                gcs_bucket_name=None,
                gcs_object_name=None,
                pdf_storage_path=None,
                original_filename=None,
                content_type=None,
                storage_backend=None,
                file_size_bytes=None,
                pdf_sha256=None,
                pdf_total_pages=0,
                pdf_processing_status=None,
                processing_status="PROCESSING",
                uploaded_at=None,
                # EPUB metadata fields
                epub_total_pages=0,
                epub_chapters_count=0,
                epub_processing_status="PROCESSING" if has_epub else None,
            )
            if epub_meta_dict is not None:
                vol_row.epub_gcs_bucket_name = epub_meta_dict["gcs_bucket_name"]
                vol_row.epub_gcs_object_name = epub_meta_dict["storage_object_path"]
                vol_row.epub_storage_path = epub_meta_dict["storage_uri"]
                vol_row.epub_original_filename = epub_meta_dict["original_filename"]
                vol_row.epub_content_type = epub_meta_dict["content_type"]
                vol_row.epub_storage_backend = epub_meta_dict["storage_backend"]
                vol_row.epub_file_size_bytes = epub_meta_dict["file_size_bytes"]
                vol_row.epub_sha256 = epub_meta_dict["sha256_checksum"]
                vol_row.epub_uploaded_at = datetime.now(timezone.utc)
            db.add(vol_row)
            db.flush()
        else:
            vol_id = vol_row.id
            if has_epub:
                vol_row.epub_processing_status = "PROCESSING"
                if epub_meta_dict is not None:
                    vol_row.epub_gcs_bucket_name = epub_meta_dict["gcs_bucket_name"]
                    vol_row.epub_gcs_object_name = epub_meta_dict["storage_object_path"]
                    vol_row.epub_storage_path = epub_meta_dict["storage_uri"]
                    vol_row.epub_original_filename = epub_meta_dict["original_filename"]
                    vol_row.epub_content_type = epub_meta_dict["content_type"]
                    vol_row.epub_storage_backend = epub_meta_dict["storage_backend"]
                    vol_row.epub_file_size_bytes = epub_meta_dict["file_size_bytes"]
                    vol_row.epub_sha256 = epub_meta_dict["sha256_checksum"]
                    vol_row.epub_uploaded_at = datetime.now(timezone.utc)
                db.flush()

        # Idempotently clear prior EPUB pages & narrator_refs for this volume before streaming inserts
        if has_epub:
            db.query(BookPage).filter(BookPage.volume_id == vol_id).delete(synchronize_session=False)
            db.query(NarratorRef).filter(
                NarratorRef.book_title == canonical_title,
                NarratorRef.volume == str(vol_num),
            ).delete(synchronize_session=False)
            db.flush()

        volume_id_cache[vol_num] = vol_id
        detected_volumes.add(vol_num)
        volume_page_seq.setdefault(vol_num, 0)
        volume_chapters_count.setdefault(vol_num, 0)
        return vol_id

    try:
        book = db.query(Book).filter(Book.id == book_id).first()
        if book is None:
            raise ValueError(f"Book '{book_id}' not found in database.")

        canonical_book_title = (book.title_arabic or book.title_english or book_id).strip()
        book_edition = getattr(book, "edition", None)

        _update_job_row(
            status_val="processing",
            message="Background indexing started.",
            mark_started=True,
        )
        db.commit()
        db.expunge_all()

        # ------------------------------------------------------------------
        # PHASE A: Optional EPUB Streaming Indexing
        # ------------------------------------------------------------------
        if epub_tmp_path:
            if not os.path.isfile(epub_tmp_path):
                raise FileNotFoundError(f"Staged EPUB temporary file missing: {epub_tmp_path}")

            # 1. Stream-archive original EPUB to storage (Google Drive / GCS / Local) in 2 MB chunks
            storage_vol_slot = 0 if is_multi_volume else int(volume_number or 1)
            try:
                stored_epub = StorageService.upload_epub_from_path(
                    book_id=book_id,
                    volume_number=storage_vol_slot,
                    file_path=epub_tmp_path,
                    original_filename=epub_original_filename or f"{book_id}.epub",
                    processing_status="PROCESSING",
                    sha256_hex=epub_sha256,
                    size_bytes=epub_size_bytes,
                )
                epub_storage_uri = stored_epub.storage_uri
                epub_meta_dict = {
                    "gcs_bucket_name": stored_epub.gcs_bucket_name,
                    "storage_object_path": stored_epub.storage_object_path,
                    "storage_uri": stored_epub.storage_uri,
                    "original_filename": stored_epub.original_filename,
                    "content_type": stored_epub.content_type,
                    "storage_backend": stored_epub.storage_backend,
                    "file_size_bytes": stored_epub.file_size_bytes,
                    "sha256_checksum": stored_epub.sha256_checksum,
                }
                if epub_storage_uri.startswith("gdrive://"):
                    gdrive_id = epub_storage_uri[len("gdrive://"):].split("/", 1)[0].strip()
                    if gdrive_id:
                        drive_url = f"https://drive.google.com/file/d/{gdrive_id}/view"
            except Exception as archive_exc:
                # In production without configured storage, surface cleanly; otherwise log and continue indexing
                if StorageService._is_production_mode():
                    logger.warning(
                        "EPUB archive upload warning for job %s (continuing Neon text indexing): %s",
                        job_id,
                        archive_exc,
                    )
                else:
                    logger.warning("EPUB local archival skipped for job %s: %s", job_id, archive_exc)

            # 2. Stream EPUB directly from disk using zipfile.ZipFile
            try:
                zf_ctx = zipfile.ZipFile(epub_tmp_path, "r")
            except zipfile.BadZipFile as bad_zip:
                raise ValueError("Uploaded EPUB is not a valid ZIP/EPUB archive.") from bad_zip

            page_batch: List[BookPage] = []
            ref_batch: List[NarratorRef] = []
            entry_seq_counter = [0]
            first_vol_id: Optional[str] = None

            def _flush_batches(force: bool = False) -> None:
                if not force and len(page_batch) < BATCH_SIZE and len(ref_batch) < BATCH_SIZE:
                    return
                if page_batch:
                    db.bulk_save_objects(page_batch)
                if ref_batch:
                    db.bulk_save_objects(ref_batch)
                _update_job_row(
                    status_val="processing",
                    message=(
                        f"Indexing volume {current_volume} "
                        f"(chapter {chapters_processed}/{total_chapters}, "
                        f"{pages_indexed} pages, {entries_indexed} entries)"
                    ),
                    first_volume_id=first_vol_id,
                )
                db.commit()
                db.expunge_all()
                page_batch.clear()
                ref_batch.clear()

            with zf_ctx as zf:
                opf_path = _find_opf_path(zf)
                if not opf_path or opf_path not in zf.namelist():
                    raise ValueError("Invalid EPUB archive: OPF package file missing.")

                spine_files, toc_map = _parse_opf_spine_and_toc(zf, opf_path)
                total_chapters = len(spine_files)
                if total_chapters == 0:
                    raise ValueError("Invalid EPUB archive: OPF spine contains zero readable chapters.")

                zip_names = zf.namelist()
                zip_exact = set(zip_names)
                zip_decoded = {urllib.parse.unquote(n): n for n in zip_names}
                zip_lower = {urllib.parse.unquote(n).lower(): n for n in zip_names}

                _update_job_row(
                    status_val="processing",
                    message=f"Opened EPUB spine ({total_chapters} chapters). Streaming chapters...",
                )
                db.commit()
                db.expunge_all()

                for idx, spine_href in enumerate(spine_files, start=1):
                    resolved_member = None
                    if spine_href in zip_exact:
                        resolved_member = spine_href
                    elif spine_href in zip_decoded:
                        resolved_member = zip_decoded[spine_href]
                    else:
                        unq = urllib.parse.unquote(spine_href)
                        if unq in zip_exact:
                            resolved_member = unq
                        elif unq.lower() in zip_lower:
                            resolved_member = zip_lower[unq.lower()]

                    if not resolved_member:
                        chapters_processed = idx
                        continue

                    # Guard against zip bombs on individual chapter members
                    info = zf.getinfo(resolved_member)
                    if info.file_size > MAX_CHAPTER_BYTES:
                        logger.warning(
                            "Skipping oversized chapter '%s' (%d bytes) in job %s",
                            resolved_member,
                            info.file_size,
                            job_id,
                        )
                        chapters_processed = idx
                        continue

                    raw_html = zf.read(resolved_member).decode("utf-8", errors="replace")
                    toc_heading = toc_map.get(spine_href) or toc_map.get(resolved_member)

                    # Parse ONE XHTML chapter at a time (soup.decompose() runs inside)
                    segments, current_volume, current_page, _ch_title = parse_chapter_streaming(
                        raw_html=raw_html,
                        current_volume=current_volume,
                        current_page=current_page,
                        is_multi_volume=is_multi_volume,
                        toc_heading=toc_heading,
                        chapter_index=idx,
                    )
                    del raw_html

                    volumes_touched_in_chapter: Set[int] = set()
                    for seg in segments:
                        seg_vol = int(seg["volume_number"])
                        vol_id = _ensure_volume(seg_vol, canonical_book_title)
                        if first_vol_id is None:
                            first_vol_id = vol_id
                        volumes_touched_in_chapter.add(seg_vol)

                        volume_page_seq[seg_vol] = volume_page_seq.get(seg_vol, 0) + 1
                        seq_pg = volume_page_seq[seg_vol]

                        page_text = seg["text_arabic"]
                        norm_text = normalize_arabic(page_text)
                        printed_pg = seg["printed_page_number"]
                        ch_title = seg["chapter_title"]

                        page_batch.append(
                            BookPage(
                                id=str(uuid.uuid4()),
                                book_id=book_id,
                                volume_id=vol_id,
                                pdf_page_number=seq_pg,
                                printed_page_number=printed_pg,
                                chapter_title=ch_title,
                                page_text_arabic=page_text,
                                searchable_text=norm_text,
                                character_count=len(page_text),
                                quality_score=100,
                                is_text_layer_valid=True,
                                extraction_method="EPUB",
                                ocr_confidence=100,
                                needs_manual_review=False,
                            )
                        )
                        pages_indexed += 1

                        refs = _extract_segment_narrator_refs(
                            book_title=canonical_book_title,
                            edition=book_edition,
                            volume_number=seg_vol,
                            page_seq_in_vol=seq_pg,
                            printed_page_number=printed_pg,
                            chapter_title=ch_title,
                            raw_text=page_text,
                            html_headings=seg["html_headings"],
                            drive_url=drive_url,
                            entry_seq_counter=entry_seq_counter,
                        )
                        if refs:
                            ref_batch.extend(refs)
                            entries_indexed += len(refs)

                        if len(page_batch) >= BATCH_SIZE or len(ref_batch) >= BATCH_SIZE:
                            _flush_batches(force=True)

                    for v_touched in volumes_touched_in_chapter:
                        volume_chapters_count[v_touched] = volume_chapters_count.get(v_touched, 0) + 1

                    chapters_processed = idx
                    del segments

                    # Periodic progress commit & garbage collection every 25 chapters
                    if chapters_processed % GC_EVERY_N_CHAPTERS == 0:
                        _flush_batches(force=True)
                        gc.collect()

                # Final flush for remaining rows
                _flush_batches(force=True)

            if pages_indexed == 0:
                raise ValueError("EPUB contained zero readable Arabic text segments across its spine.")

            # Finalize per-volume EPUB stats without touching PDF columns
            for vol_num, vol_id in volume_id_cache.items():
                v_pages = volume_page_seq.get(vol_num, 0)
                v_chaps = volume_chapters_count.get(vol_num, 0)
                vol_rec = db.query(BookVolume).filter(BookVolume.id == vol_id).first()
                if vol_rec is not None:
                    vol_rec.epub_total_pages = v_pages
                    vol_rec.epub_chapters_count = v_chaps
                    vol_rec.epub_processing_status = "INDEXED"
                    has_existing_pdf = bool(vol_rec.pdf_storage_path or vol_rec.gcs_object_name)
                    if not has_existing_pdf:
                        vol_rec.total_pages = v_pages
                        vol_rec.processing_status = "INDEXED"

            book_rec = db.query(Book).filter(Book.id == book_id).first()
            if book_rec is not None:
                max_vol = max(detected_volumes) if detected_volumes else int(volume_number or 1)
                book_rec.total_volumes = max(int(book_rec.total_volumes or 1), max_vol)
                book_rec.is_verified = True
            db.commit()
            db.expunge_all()

        # ------------------------------------------------------------------
        # PHASE B: Optional PDF Upload to Customer Digital Library (Zero OCR)
        # ------------------------------------------------------------------
        if pdf_tmp_path:
            if not os.path.isfile(pdf_tmp_path):
                raise FileNotFoundError(f"Staged PDF temporary file missing: {pdf_tmp_path}")

            target_pdf_vol = int(volume_number or 1)
            pdf_page_count = _count_pdf_pages_from_path(pdf_tmp_path)

            vol_rec = (
                db.query(BookVolume)
                .filter(BookVolume.book_id == book_id, BookVolume.volume_number == target_pdf_vol)
                .first()
            )
            if vol_rec is None:
                vol_rec = BookVolume(
                    id=str(uuid.uuid4()),
                    book_id=book_id,
                    volume_number=target_pdf_vol,
                    volume_title=f"الجزء {target_pdf_vol}",
                    total_pages=pdf_page_count,
                    pdf_total_pages=pdf_page_count,
                    pdf_processing_status="READY",
                    processing_status="READY",
                )
                db.add(vol_rec)
                db.flush()

            stored_pdf = StorageService.upload_pdf_from_path(
                book_id=book_id,
                volume_number=target_pdf_vol,
                file_path=pdf_tmp_path,
                original_filename=pdf_original_filename or f"{book_id}_vol_{target_pdf_vol}.pdf",
                processing_status="READY",
                sha256_hex=pdf_sha256,
                size_bytes=pdf_size_bytes,
                db=db,
                volume=vol_rec,
            )
            vol_rec.pdf_total_pages = pdf_page_count
            vol_rec.total_pages = pdf_page_count
            vol_rec.pdf_processing_status = "READY"
            vol_rec.processing_status = "READY"
            pdf_storage_uri = stored_pdf.storage_uri
            pdf_status = "READY"
            detected_volumes.add(target_pdf_vol)
            volume_id_cache.setdefault(target_pdf_vol, vol_rec.id)

            book_rec = db.query(Book).filter(Book.id == book_id).first()
            if book_rec is not None:
                book_rec.total_volumes = max(int(book_rec.total_volumes or 1), target_pdf_vol)
            db.commit()
            db.expunge_all()

        # ------------------------------------------------------------------
        # Mark Job Completed
        # ------------------------------------------------------------------
        summary_parts: List[str] = []
        if has_epub:
            summary_parts.append(
                f"Indexed {pages_indexed} pages and {entries_indexed} narrator entries "
                f"across {len(detected_volumes)} volume(s) ({chapters_processed} chapters)."
            )
        if has_pdf:
            summary_parts.append(f"Saved PDF to Digital Library ({pdf_storage_uri}).")

        first_vid = next(iter(volume_id_cache.values()), None)
        _update_job_row(
            status_val="completed",
            message=" ".join(summary_parts) or "Upload completed.",
            mark_completed=True,
            first_volume_id=first_vid,
        )
        db.commit()
        logger.info(
            "Admin upload job %s completed: book=%s volumes=%d chapters=%d/%d pages=%d entries=%d",
            job_id,
            book_id,
            len(detected_volumes),
            chapters_processed,
            total_chapters,
            pages_indexed,
            entries_indexed,
        )

    except Exception as exc:
        err_summary = f"{type(exc).__name__}: {str(exc)}"
        logger.exception("Admin upload job %s failed: %s", job_id, err_summary)
        try:
            db.rollback()
            _update_job_row(
                status_val="failed",
                message=f"Indexing failed: {err_summary[:300]}",
                error_msg=err_summary,
                mark_completed=True,
            )
            db.commit()
        except Exception as inner_exc:
            logger.error("Failed to record job %s failure status on original session: %s", job_id, inner_exc)
            # Last-resort fresh session in case Neon dropped the socket mid-failure
            fallback_db = None
            try:
                fallback_db = session_factory() if session_factory is not None else create_worker_session()
                fallback_db.query(IndexJob).filter(IndexJob.id == job_id).update(
                    {
                        "status": "failed",
                        "error_log": err_summary[:4000],
                        "completed_at": datetime.now(timezone.utc),
                    },
                    synchronize_session=False,
                )
                fallback_db.commit()
            except Exception as fb_exc:
                logger.error("Fallback failure recording also failed for job %s: %s", job_id, fb_exc)
            finally:
                if fallback_db is not None:
                    fallback_db.close()
    finally:
        try:
            db.close()
        except Exception:
            pass
        _cleanup_temp_files(epub_tmp_path, pdf_tmp_path)
        gc.collect()
