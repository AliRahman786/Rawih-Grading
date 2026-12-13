"""
Streaming, Low-Memory, Multi-Volume Turath.io / Shamela EPUB Parser.

Architecture:
  - Opens `.epub` archives directly via Python's `zipfile.ZipFile` (zero heavyweight EPUB SDKs).
  - Parses `META-INF/container.xml` -> OPF `<manifest>` + `<spine>` safely regardless of XML
    namespaces, falling back to sorted `.xhtml`/`.html` members if OPF is missing or malformed.
  - Streams ONE XHTML spine file at a time via `BeautifulSoup` (`lxml`) and explicitly calls
    `soup.decompose()` after each file in a `finally` block to guarantee bounded RAM usage
    on multi-volume classical Rijal corpora. (Includes a stdlib `HTMLParser` fallback only if
    `beautifulsoup4` is unavailable in a minimal local environment.)
  - Deterministic 3-tier volume & page tracking:
      1. Inline/footer combined `vol/page` markers (`1/245`, `(2/110)`, `ج 3 ص 45`, `epub:type="pagebreak"`).
      2. TOC (`nav.xhtml` / `toc.ncx`) or heading volume boundaries (`الجزء ...`, `المجلد ...`, `ج ...`,
         supporting Arabic ordinals `الأول`..`الأربعون` and numerals).
      3. Page-reset fallback (`new_page == 1` after `last_page > 10` increments `current_volume`).
"""

from __future__ import annotations

import html
from html.parser import HTMLParser
import json
import logging
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple

try:
    from bs4 import BeautifulSoup, NavigableString, Tag

    _HAS_BS4 = True
    try:
        import lxml  # noqa: F401

        _BS_PARSER = "lxml"
    except ImportError:
        _BS_PARSER = "html.parser"
except ImportError:
    BeautifulSoup = None  # type: ignore[assignment,misc]
    NavigableString = None  # type: ignore[assignment,misc]
    Tag = None  # type: ignore[assignment,misc]
    _HAS_BS4 = False
    _BS_PARSER = "stdlib"

from etl.arabic_utils import extract_grading_tags, normalize_arabic, to_western_digits

logger = logging.getLogger("rawihgrading.epub_parser")

_WHITESPACE_RE = re.compile(r"\s+")
_INVISIBLE_CHARS_RE = re.compile(r"[\u200B-\u200F\uFEFF]")
_DIACRITICS_TATWEEL_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_ARABIC_LETTER_RE = re.compile(r"[\u0621-\u064A\u0671]")

# Expands self-closing XHTML inline tags (e.g., <span epub:type="pagebreak" title="16"/>)
# so HTML5 parsers (lxml / html.parser) never leave them open across subsequent sibling blocks.
_SELF_CLOSING_INLINE_RE = re.compile(
    r"<(span|a|div|p)\b([^>]*?)\s*/>",
    re.IGNORECASE,
)

# ==============================================================================
# ARABIC VOLUME ORDINAL PARSER (1..40 + NUMERALS)
# ==============================================================================
_ARABIC_ORDINAL_UNITS: Dict[str, int] = {
    "اول": 1,
    "اولي": 1,
    "حادي": 1,
    "حاديه": 1,
    "واحد": 1,
    "واحده": 1,
    "ثاني": 2,
    "ثانيه": 2,
    "اثنان": 2,
    "اثنين": 2,
    "ثالث": 3,
    "ثالثه": 3,
    "ثلاث": 3,
    "ثلاثه": 3,
    "رابع": 4,
    "رابعه": 4,
    "اربع": 4,
    "اربعه": 4,
    "خامس": 5,
    "خامسه": 5,
    "خمس": 5,
    "خمسه": 5,
    "سادس": 6,
    "سادسه": 6,
    "ست": 6,
    "سته": 6,
    "سابع": 7,
    "سابعه": 7,
    "سبع": 7,
    "سبعه": 7,
    "ثامن": 8,
    "ثامنه": 8,
    "ثمان": 8,
    "ثماني": 8,
    "ثمانيه": 8,
    "تاسع": 9,
    "تاسعه": 9,
    "تسع": 9,
    "تسعه": 9,
    "عاشر": 10,
    "عاشره": 10,
    "عشر": 10,
    "عشره": 10,
}

_ARABIC_ORDINAL_TENS: Dict[str, int] = {
    "عشرون": 20,
    "عشرين": 20,
    "ثلاثون": 30,
    "ثلاثين": 30,
    "اربعون": 40,
    "اربعين": 40,
}


def _strip_al(token: str) -> str:
    if token.startswith("ال") and len(token) > 3:
        return token[2:]
    return token


def parse_arabic_ordinal(raw_text: str) -> Optional[int]:
    """
    Parses Arabic volume ordinals (`الأول`..`الأربعون`, masculine/feminine, nominative/oblique)
    as well as Western/Arabic-Indic integers (1..60).
    """
    if not raw_text:
        return None

    western = to_western_digits(raw_text).strip()
    num_match = re.match(r"^(\d{1,2})(?:\b|$)", western)
    if num_match:
        val = int(num_match.group(1))
        return val if 1 <= val <= 60 else None

    norm = normalize_arabic(western)
    if not norm:
        return None

    tokens = norm.split()
    if not tokens:
        return None

    if tokens[0].isdigit():
        val = int(tokens[0])
        return val if 1 <= val <= 60 else None

    # 1. Compound 21..39: e.g. "الحادي والعشرون" / "الحادي و العشرون" / "الثاني والثلاثين"
    if len(tokens) >= 2:
        t0 = _strip_al(tokens[0])
        if t0 in _ARABIC_ORDINAL_UNITS and _ARABIC_ORDINAL_UNITS[t0] <= 9:
            unit_val = _ARABIC_ORDINAL_UNITS[t0]
            t1 = tokens[1]
            if t1.startswith("و") and len(t1) > 2:
                ten_cand = _strip_al(t1[1:])
                if ten_cand in _ARABIC_ORDINAL_TENS:
                    return _ARABIC_ORDINAL_TENS[ten_cand] + unit_val
            if t1 == "و" and len(tokens) >= 3:
                ten_cand = _strip_al(tokens[2])
                if ten_cand in _ARABIC_ORDINAL_TENS:
                    return _ARABIC_ORDINAL_TENS[ten_cand] + unit_val
            t1_bare = _strip_al(t1)
            if t1_bare in ("عشر", "عشره"):
                return 10 + unit_val

    # 2. Pure tens: 20, 30, 40
    t0 = _strip_al(tokens[0])
    if t0 in _ARABIC_ORDINAL_TENS:
        return _ARABIC_ORDINAL_TENS[t0]

    # 3. Pure units: 1..10
    if t0 in _ARABIC_ORDINAL_UNITS:
        return _ARABIC_ORDINAL_UNITS[t0]

    return None


# ==============================================================================
# VOLUME & PAGE DETECTION REGEXES (OPERATING ON DIACRITIC-STRIPPED WESTERN TEXT)
# ==============================================================================

# Priority 1A: Explicit "ج 3 ص 45" / "الجزء 2 صفحة 110" / "مجلد 4 ص: 12"
_EXPLICIT_VOL_PAGE_RE = re.compile(
    r"(?:^|[\s\(\[\{،\-–—])(?:ج|الجزء|جزء|المجلد|مجلد)\s*[:：\-]?\s*(\d{1,2})\s*"
    r"[,،\-–—/\s]+\s*(?:ص|صفحة|الصفحة|صفحه|الصفحه)\s*[:：\-]?\s*(\d{1,4})(?=$|[\s\)\]\}\.,،؛:\-–—])"
)

# Priority 1B: Bracketed combined vol/page like (2/110), [1/245], {3/45}
_BRACKETED_VOL_PAGE_RE = re.compile(
    r"[\(\[\{]\s*(\d{1,2})\s*/\s*(\d{1,4})\s*[\)\]\}]"
)

# Priority 1C: Standalone line / footer combined vol/page like "1/245" or "2 / 110"
_STANDALONE_VOL_PAGE_RE = re.compile(
    r"^\s*(?:ص\s*)?(\d{1,2})\s*/\s*(\d{1,4})\s*$"
)

# Single page marker (bracketed or standalone): [ص: 123], (ص 45), ص: 123, صفحة 123
_STRICT_SINGLE_PAGE_RE = re.compile(
    r"(?:[\(\[\{]\s*(?:ص|صفحة|الصفحة|صفحه|الصفحه)\s*[:：\.\-]?\s*(\d{1,4})\s*[\)\]\}]"
    r"|^\s*(?:ص|صفحة|الصفحة|صفحه|الصفحه)\s*[:：\.\-]?\s*(\d{1,4})\s*$)"
)

# Standalone pure numeric footer (e.g. "- 245 -" or "[245]" or "245" in a pagebreak span)
_PURE_PAGE_NUM_RE = re.compile(r"^\s*[\(\[\{\-–—]?\s*(\d{1,4})\s*[\)\]\}\-–—]?\s*$")

# Priority 2: Volume boundary declaration in TOC or headings (matched on diacritic-stripped text)
_VOLUME_BOUNDARY_RE = re.compile(
    r"(?:^|[\s\(\[\{\-–—:،])(?:الجزء|جزء|المجلد|مجلد|ج(?=\s*[:：\-]?\s*\d))\s*[:：\-]?\s*"
    r"([^\n\r\.\(\)\[\]\{\}،؛\-–—:]{1,45})"
)
_LATIN_VOLUME_BOUNDARY_RE = re.compile(
    r"\b(?:volume|vol\.?)\s*[:\-]?\s*(\d{1,2})\b",
    re.IGNORECASE,
)

# Numbered biography entry header: "1234 - مالك بن أنس", "(1234) أبو هريرة", "[1234] سفيان"
_NUMBERED_ENTRY_RE = re.compile(
    r"^\s*[\[\(\{]?\s*(\d{1,6})\s*[\]\)\}]?\s*[-–—:.\u060C\)]\s*(.+)$"
)

_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
_BLOCK_TAGS = frozenset(
    {"p", "div", "li", "blockquote", "dd", "dt", "tr", "section", "article", "header", "footer", "pre"}
)
_TITLE_CLASS_RE = re.compile(
    r"\b(?:title|heading|head|tarjama|narrator|chapter|part|volume|book-title)\b",
    re.IGNORECASE,
)
_PAGE_CLASS_RE = re.compile(
    r"(?:^|\b)(?:page|pagenum|page-num|page-number|pagebreak|page-break|pgnum|foot-page)(?:\b|$)",
    re.IGNORECASE,
)
_PAGE_ID_RE = re.compile(r"^(?:page|pg|p)[_\-]?(\d{1,4})$", re.IGNORECASE)


@dataclass(frozen=True)
class EpubMetadata:
    title: Optional[str] = None
    author: Optional[str] = None
    edition: Optional[str] = None
    language: Optional[str] = "ar"


@dataclass(frozen=True)
class ParsedEntry:
    volume: int
    page_number: int
    entry_number: Optional[str]
    header_display: str
    body_display: str
    header_norm: str
    body_norm: str
    grading_tags_json: str


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _normalize_zip_path(path: str) -> str:
    parts: List[str] = []
    for part in path.replace("\\", "/").split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "/".join(parts)


def _clean_verbatim_text(text: str) -> str:
    """Preserves exact Arabic characters & diacritics while removing invisible marks and collapsing spaces."""
    if not text:
        return ""
    cleaned = html.unescape(text).replace("\u00A0", " ")
    cleaned = _INVISIBLE_CHARS_RE.sub("", cleaned)
    cleaned = unicodedata.normalize("NFC", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip()


def _prep_marker_text(text: str) -> str:
    """Strips Arabic tashkeel/tatweel and converts digits to Western 0-9 for marker detection only."""
    if not text:
        return ""
    western = to_western_digits(unicodedata.normalize("NFC", text))
    return _DIACRITICS_TATWEEL_RE.sub("", western).strip()


def _preprocess_xhtml_bytes(raw_bytes: bytes) -> str:
    decoded = raw_bytes.decode("utf-8", errors="replace")
    return _SELF_CLOSING_INLINE_RE.sub(r"<\1\2></\1>", decoded)


def detect_volume_from_text(text: str) -> Optional[int]:
    """
    Detects a volume boundary declaration from a TOC label or heading
    (`الجزء الثاني`, `المجلد الثالث والعشرون`, `ج 4`, `Volume 2`), tolerating vocalization.
    """
    if not text:
        return None
    prepared = _prep_marker_text(text)
    m = _VOLUME_BOUNDARY_RE.search(prepared)
    if m:
        candidate = m.group(1).strip()
        vol = parse_arabic_ordinal(candidate)
        if vol is not None:
            return vol
    m_lat = _LATIN_VOLUME_BOUNDARY_RE.search(prepared)
    if m_lat:
        vol = int(m_lat.group(1))
        if 1 <= vol <= 60:
            return vol
    return None


def _is_pure_volume_divider(text: str, detected_vol: Optional[int]) -> bool:
    """Returns True when a short heading is strictly a volume divider rather than a narrator biography."""
    if detected_vol is None:
        return False
    cleaned = _clean_verbatim_text(text)
    if len(cleaned) > 90:
        return False
    if _NUMBERED_ENTRY_RE.match(to_western_digits(cleaned)):
        return False
    words = normalize_arabic(cleaned).split()
    return len(words) <= 8


def detect_vol_page_marker(text: str, allow_standalone_number: bool = False) -> Tuple[Optional[int], Optional[int]]:
    """
    Priority 1 detector: extracts `(volume, page)` from inline/footer/pagebreak text.
    Returns `(vol_or_None, page_or_None)`.
    """
    if not text:
        return None, None
    prepared = _prep_marker_text(text)
    if not prepared:
        return None, None

    # 1A. Explicit "ج 3 ص 45" / "الجزء 2 صفحة 110"
    m = _EXPLICIT_VOL_PAGE_RE.search(prepared)
    if m:
        vol, pg = int(m.group(1)), int(m.group(2))
        if 1 <= vol <= 60 and 1 <= pg <= 20000:
            return vol, pg

    # 1B. Bracketed combined vol/page "(2/110)" / "[1/245]"
    m = _BRACKETED_VOL_PAGE_RE.search(prepared)
    if m:
        vol, pg = int(m.group(1)), int(m.group(2))
        if 1 <= vol <= 60 and 1 <= pg <= 20000:
            return vol, pg

    # 1C. Standalone footer/line combined vol/page "1/245"
    m = _STANDALONE_VOL_PAGE_RE.match(prepared)
    if m:
        vol, pg = int(m.group(1)), int(m.group(2))
        if 1 <= vol <= 60 and 1 <= pg <= 20000:
            return vol, pg

    # 1D. Strict single-page marker "[ص: 123]" / "(ص 45)" / standalone "صفحة 123"
    m = _STRICT_SINGLE_PAGE_RE.search(prepared)
    if m:
        raw_pg = m.group(1) or m.group(2)
        if raw_pg:
            pg = int(raw_pg)
            if 1 <= pg <= 20000:
                return None, pg

    # 1E. Pure numeric page marker (only inside explicit pagebreak elements / page spans)
    if allow_standalone_number:
        m = _PURE_PAGE_NUM_RE.match(prepared)
        if m:
            pg = int(m.group(1))
            if 1 <= pg <= 20000:
                return None, pg

    return None, None


def _is_pagebreak_attrs(attrs: Dict[str, str]) -> bool:
    epub_type = (attrs.get("epub:type", "") or attrs.get("type", "")).lower()
    role = attrs.get("role", "").lower()
    if "pagebreak" in epub_type or role == "doc-pagebreak":
        return True
    classes = attrs.get("class", "")
    if classes and _PAGE_CLASS_RE.search(classes):
        return True
    tag_id = attrs.get("id", "").strip()
    if tag_id and _PAGE_ID_RE.match(tag_id):
        return True
    return False


def _extract_pagebreak_from_attrs(attrs: Dict[str, str], inner_text: str) -> Tuple[Optional[int], Optional[int]]:
    candidates: List[str] = []
    for attr in ("title", "aria-label", "data-page", "data-page-number", "data-vol-page"):
        val = attrs.get(attr, "").strip()
        if val:
            candidates.append(val)
    cleaned_inner = _clean_verbatim_text(inner_text)
    if cleaned_inner:
        candidates.append(cleaned_inner)
    tag_id = attrs.get("id", "").strip()
    if tag_id:
        m_id = _PAGE_ID_RE.match(tag_id)
        if m_id:
            candidates.append(m_id.group(1))

    for cand in candidates:
        vol, pg = detect_vol_page_marker(cand, allow_standalone_number=True)
        if vol is not None or pg is not None:
            return vol, pg
    return None, None


def _tag_attrs_dict(tag: Tag) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for k, v in (tag.attrs or {}).items():
        if isinstance(v, list):
            out[str(k).lower()] = " ".join(str(x) for x in v)
        elif v is not None:
            out[str(k).lower()] = str(v)
    return out


def _is_pagebreak_tag(tag: Tag) -> bool:
    return _is_pagebreak_attrs(_tag_attrs_dict(tag))


def _extract_pagebreak_from_tag(tag: Tag) -> Tuple[Optional[int], Optional[int]]:
    return _extract_pagebreak_from_attrs(_tag_attrs_dict(tag), tag.get_text(" ", strip=True))


def _is_title_classed_tag(tag: Tag) -> bool:
    classes = " ".join(tag.get("class") or [])
    return bool(classes and _TITLE_CLASS_RE.search(classes))


def _is_pure_marker_text(text: str) -> bool:
    """Returns True if a block contains ONLY a page/vol marker and no scholarly prose."""
    prepared = _prep_marker_text(text)
    if not prepared:
        return True
    if _STANDALONE_VOL_PAGE_RE.match(prepared):
        return True
    if _PURE_PAGE_NUM_RE.match(prepared):
        return True
    if re.match(
        r"^\s*[\(\[\{]?\s*(?:ص|صفحة|الصفحة|صفحه|الصفحه)\s*[:：\.\-]?\s*\d{1,4}\s*[\)\]\}]?\s*$",
        prepared,
    ):
        return True
    if re.match(
        r"^\s*[\(\[\{]?\s*(?:ج|الجزء|جزء|المجلد|مجلد)\s*[:：\-]?\s*\d{1,2}\s*[,،\-–—/\s]*\s*"
        r"(?:ص|صفحة|الصفحة|صفحه|الصفحه)\s*[:：\-]?\s*\d{1,4}\s*[\)\]\}]?\s*$",
        prepared,
    ):
        return True
    if re.match(r"^\s*[\(\[\{]\s*\d{1,2}\s*/\s*\d{1,4}\s*[\)\]\}]\s*$", prepared):
        return True
    return False


def _extract_entry_number(header_text: str) -> Optional[str]:
    western = to_western_digits(header_text)
    m = _NUMBERED_ENTRY_RE.match(western)
    if m and _ARABIC_LETTER_RE.search(m.group(2)):
        return m.group(1)
    return None


def _find_opf_path(zf: zipfile.ZipFile) -> Optional[str]:
    names = zf.namelist()
    container_member = None
    for name in names:
        if name.lower() == "meta-inf/container.xml":
            container_member = name
            break
    if container_member:
        try:
            root = ET.fromstring(zf.read(container_member))
            for elem in root.iter():
                if _local_name(elem.tag) == "rootfile":
                    full_path = elem.attrib.get("full-path")
                    if full_path:
                        return _normalize_zip_path(full_path)
        except Exception as exc:
            logger.warning("Malformed META-INF/container.xml: %s", exc)

    for name in sorted(names):
        if name.lower().endswith(".opf"):
            return name
    return None


def _resolve_zip_member(
    target_path: str,
    exact_set: Set[str],
    decoded_map: Dict[str, str],
    lower_map: Dict[str, str],
) -> Optional[str]:
    norm = _normalize_zip_path(target_path)
    if norm in exact_set:
        return norm
    unquoted = _normalize_zip_path(urllib.parse.unquote(target_path))
    if unquoted in exact_set:
        return unquoted
    if norm in decoded_map:
        return decoded_map[norm]
    if unquoted in decoded_map:
        return decoded_map[unquoted]
    low = unquoted.lower()
    if low in lower_map:
        return lower_map[low]
    return None


def _parse_opf_package(
    zf: zipfile.ZipFile,
    opf_path: Optional[str],
) -> Tuple[EpubMetadata, List[str], List[str]]:
    """
    Parses OPF metadata, spine document paths, and TOC paths (`nav.xhtml` / `toc.ncx`).
    Falls back to sorted `.xhtml`/`.html` archive members if OPF is missing or malformed.
    """
    zip_names = zf.namelist()
    exact_set = set(zip_names)
    decoded_map = {_normalize_zip_path(urllib.parse.unquote(n)): n for n in zip_names}
    lower_map = {_normalize_zip_path(urllib.parse.unquote(n)).lower(): n for n in zip_names}

    meta_title: Optional[str] = None
    meta_author: Optional[str] = None
    meta_edition: Optional[str] = None
    meta_lang: Optional[str] = "ar"
    manifest: Dict[str, Tuple[str, str, str]] = {}
    spine_ids: List[str] = []
    toc_paths: List[str] = []
    opf_dir = ""

    if opf_path:
        resolved_opf = _resolve_zip_member(opf_path, exact_set, decoded_map, lower_map)
        if resolved_opf:
            if "/" in resolved_opf:
                opf_dir = resolved_opf.rsplit("/", 1)[0] + "/"
            try:
                opf_bytes = zf.read(resolved_opf)
                root = ET.fromstring(opf_bytes)
                for elem in root.iter():
                    lname = _local_name(elem.tag)
                    text_val = (elem.text or "").strip()
                    if lname == "title" and text_val and not meta_title:
                        meta_title = _clean_verbatim_text(text_val)
                    elif lname == "creator" and text_val and not meta_author:
                        meta_author = _clean_verbatim_text(text_val)
                    elif lname == "publisher" and text_val and not meta_edition:
                        meta_edition = _clean_verbatim_text(text_val)
                    elif lname == "language" and text_val:
                        meta_lang = text_val
                    elif lname == "item":
                        item_id = elem.attrib.get("id", "")
                        href = elem.attrib.get("href", "")
                        media_type = elem.attrib.get("media-type", "").lower()
                        props = elem.attrib.get("properties", "").lower()
                        if item_id and href:
                            manifest[item_id] = (href, media_type, props)
                            if "nav" in props.split() or "ncx" in media_type or href.lower().endswith(".ncx"):
                                full = opf_dir + href if opf_dir and not href.startswith("/") else href
                                resolved_toc = _resolve_zip_member(full, exact_set, decoded_map, lower_map)
                                if resolved_toc and resolved_toc not in toc_paths:
                                    toc_paths.append(resolved_toc)
                    elif lname == "itemref":
                        idref = elem.attrib.get("idref", "")
                        if idref:
                            spine_ids.append(idref)
            except Exception as exc:
                logger.warning("Malformed OPF '%s': %s. Falling back to archive scan.", resolved_opf, exc)

    spine_members: List[str] = []
    nav_set = {p for p in toc_paths if not p.lower().endswith(".ncx")}

    for idref in spine_ids:
        entry = manifest.get(idref)
        if not entry:
            continue
        href, media_type, props = entry
        if "nav" in props.split():
            continue
        if media_type and not any(k in media_type for k in ("html", "xhtml", "xml")):
            continue
        clean_href = href.split("#", 1)[0]
        full = opf_dir + clean_href if opf_dir and not clean_href.startswith("/") else clean_href
        resolved = _resolve_zip_member(full, exact_set, decoded_map, lower_map)
        if resolved and resolved not in spine_members:
            spine_members.append(resolved)

    if not spine_members:
        for name in sorted(zip_names):
            low = name.lower()
            if low.endswith((".xhtml", ".html", ".htm")) and name not in nav_set:
                if Path(low).name in ("nav.xhtml", "toc.xhtml", "nav.html", "toc.html"):
                    if name not in toc_paths:
                        toc_paths.append(name)
                    continue
                spine_members.append(name)

    if not toc_paths:
        for name in sorted(zip_names):
            low = name.lower()
            if low.endswith(".ncx") or Path(low).name in ("nav.xhtml", "toc.xhtml", "nav.html", "toc.html"):
                toc_paths.append(name)

    metadata = EpubMetadata(
        title=meta_title,
        author=meta_author,
        edition=meta_edition,
        language=meta_lang,
    )
    return metadata, spine_members, toc_paths


class _StdlibAnchorExtractor(HTMLParser):
    """Lightweight stdlib HTML anchor extractor used only if bs4 is absent."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: List[Tuple[str, str]] = []
        self._href: Optional[str] = None
        self._buf: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag.lower() == "a":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("href"):
                self._href = attr_map["href"]
                self._buf = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, "".join(self._buf)))
            self._href = None
            self._buf = []


def _parse_toc_volume_map(
    zf: zipfile.ZipFile,
    toc_paths: List[str],
    exact_set: Set[str],
    decoded_map: Dict[str, str],
    lower_map: Dict[str, str],
) -> Dict[str, int]:
    """
    Priority 2 helper: scans `nav.xhtml` and `toc.ncx` for volume boundary entries
    (`الجزء الثاني`, `المجلد الثالث`, `ج 2`, etc.) and maps target spine file paths -> volume int.
    """
    vol_map: Dict[str, int] = {}

    for toc_member in toc_paths:
        toc_dir = toc_member.rsplit("/", 1)[0] + "/" if "/" in toc_member else ""
        try:
            raw = zf.read(toc_member)
        except Exception as exc:
            logger.warning("Could not read TOC member '%s': %s", toc_member, exc)
            continue

        if toc_member.lower().endswith(".ncx"):
            try:
                root = ET.fromstring(raw)
                for nav_point in root.iter():
                    if _local_name(nav_point.tag) != "navpoint":
                        continue
                    label_parts: List[str] = []
                    src_href: Optional[str] = None
                    for child in nav_point:
                        cname = _local_name(child.tag)
                        if cname == "navlabel":
                            for sub in child.iter():
                                if _local_name(sub.tag) == "text" and sub.text:
                                    label_parts.append(sub.text)
                        elif cname == "content":
                            src_href = child.attrib.get("src")
                    if label_parts and src_href:
                        vol = detect_volume_from_text(" ".join(label_parts))
                        if vol is not None:
                            clean_href = src_href.split("#", 1)[0]
                            full = toc_dir + clean_href if toc_dir and not clean_href.startswith("/") else clean_href
                            resolved = _resolve_zip_member(full, exact_set, decoded_map, lower_map)
                            if resolved and resolved not in vol_map:
                                vol_map[resolved] = vol
            except Exception as exc:
                logger.warning("Malformed NCX TOC '%s': %s", toc_member, exc)
        else:
            links: List[Tuple[str, str]] = []
            if _HAS_BS4:
                soup: Optional[BeautifulSoup] = None
                try:
                    soup = BeautifulSoup(_preprocess_xhtml_bytes(raw), _BS_PARSER)
                    for link in soup.find_all("a", href=True):
                        links.append((str(link.get("href", "")), link.get_text(" ", strip=True)))
                except Exception as exc:
                    logger.warning("Malformed nav XHTML TOC '%s': %s", toc_member, exc)
                finally:
                    if soup is not None:
                        soup.decompose()
            else:
                try:
                    parser = _StdlibAnchorExtractor()
                    parser.feed(_preprocess_xhtml_bytes(raw))
                    links = parser.links
                except Exception as exc:
                    logger.warning("Malformed nav XHTML TOC '%s': %s", toc_member, exc)

            for raw_href, raw_label in links:
                label = _clean_verbatim_text(raw_label)
                href = raw_href.split("#", 1)[0].strip()
                if not label or not href:
                    continue
                vol = detect_volume_from_text(label)
                if vol is not None:
                    full = toc_dir + href if toc_dir and not href.startswith("/") else href
                    resolved = _resolve_zip_member(full, exact_set, decoded_map, lower_map)
                    if resolved and resolved not in vol_map:
                        vol_map[resolved] = vol

    return vol_map


def _has_block_descendant(tag: Tag) -> bool:
    for child in tag.descendants:
        if isinstance(child, Tag) and (child.name in _HEADING_TAGS or child.name in _BLOCK_TAGS):
            return True
    return False


def _extract_text_excluding_pagebreaks(tag: Tag) -> str:
    """Extracts text from a block element while omitting nested explicit pagebreak spans."""
    parts: List[str] = []

    def _walk(node: object) -> None:
        if isinstance(node, NavigableString):
            parts.append(str(node))
        elif isinstance(node, Tag):
            if node.name in ("script", "style", "noscript"):
                return
            if node is not tag and _is_pagebreak_tag(node):
                return
            for child in node.children:
                _walk(child)

    _walk(tag)
    return _clean_verbatim_text(" ".join(parts))


def _iter_dom_events(root: Tag) -> Iterator[Tuple[str, object]]:
    """
    Walks a spine chapter BeautifulSoup DOM in exact reading order, yielding typed events:
      - ("pagebreak", (vol_or_None, page_or_None))
      - ("heading", text)
      - ("block", text)
    """

    def _visit(node: Tag) -> Iterator[Tuple[str, object]]:
        for child in node.children:
            if not isinstance(child, Tag):
                continue
            cname = (child.name or "").lower()
            if cname in ("script", "style", "noscript", "head"):
                continue

            if _is_pagebreak_tag(child):
                vol, pg = _extract_pagebreak_from_tag(child)
                if vol is not None or pg is not None:
                    yield ("pagebreak", (vol, pg))
                if _has_block_descendant(child):
                    yield from _visit(child)
                continue

            if cname in _HEADING_TAGS:
                for pb in child.find_all(_is_pagebreak_tag):
                    vol, pg = _extract_pagebreak_from_tag(pb)
                    if vol is not None or pg is not None:
                        yield ("pagebreak", (vol, pg))
                text = _extract_text_excluding_pagebreaks(child)
                if text:
                    yield ("heading", text)
                continue

            if cname in _BLOCK_TAGS and _has_block_descendant(child):
                yield from _visit(child)
                continue

            if cname in _BLOCK_TAGS:
                for pb in child.find_all(_is_pagebreak_tag):
                    vol, pg = _extract_pagebreak_from_tag(pb)
                    if vol is not None or pg is not None:
                        yield ("pagebreak", (vol, pg))

                text = _extract_text_excluding_pagebreaks(child)
                if not text:
                    continue

                if _is_title_classed_tag(child) and len(text) <= 240:
                    yield ("heading", text)
                else:
                    title_span = child.find(
                        lambda t: isinstance(t, Tag)
                        and t is not child
                        and t.name in ("span", "b", "strong", "a")
                        and _is_title_classed_tag(t)
                    )
                    if title_span is not None:
                        span_text = _clean_verbatim_text(title_span.get_text(" ", strip=True))
                        if span_text and span_text == text and len(span_text) <= 240:
                            yield ("heading", span_text)
                            continue
                    yield ("block", text)
                continue

            if _is_title_classed_tag(child):
                text = _extract_text_excluding_pagebreaks(child)
                if text and len(text) <= 240:
                    yield ("heading", text)
                continue

            yield from _visit(child)

    yield from _visit(root)


class _StdlibChapterEventParser(HTMLParser):
    """Fallback stdlib XHTML event extractor used ONLY if `beautifulsoup4` is not installed."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_text: str = ""
        self.events: List[Tuple[str, object]] = []
        self._skip_depth = 0
        self._in_title = False
        self._title_buf: List[str] = []
        self._pb_depth = 0
        self._pb_attrs: Optional[Dict[str, str]] = None
        self._pb_buf: List[str] = []
        self._active_kind: Optional[str] = None
        self._active_tag: Optional[str] = None
        self._active_buf: List[str] = []

    def _flush_active(self) -> None:
        if self._active_kind and self._active_buf:
            text = _clean_verbatim_text(" ".join(self._active_buf))
            if text:
                self.events.append((self._active_kind, text))
        self._active_kind = None
        self._active_tag = None
        self._active_buf = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t in ("script", "style", "noscript"):
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t == "title":
            self._in_title = True
            self._title_buf = []
            return
        if _is_pagebreak_attrs(attr_map):
            self._pb_depth += 1
            self._pb_attrs = attr_map
            self._pb_buf = []
            return
        if t in _HEADING_TAGS:
            self._flush_active()
            self._active_kind = "heading"
            self._active_tag = t
            self._active_buf = []
        elif t in _BLOCK_TAGS:
            self._flush_active()
            classes = attr_map.get("class", "")
            self._active_kind = "heading" if (classes and _TITLE_CLASS_RE.search(classes)) else "block"
            self._active_tag = t
            self._active_buf = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self._title_buf.append(data)
            return
        if self._pb_depth > 0:
            self._pb_buf.append(data)
            return
        if self._active_kind is not None:
            self._active_buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style", "noscript"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth > 0:
            return
        if t == "title" and self._in_title:
            self.title_text = _clean_verbatim_text("".join(self._title_buf))
            self._in_title = False
            return
        if self._pb_depth > 0:
            self._pb_depth -= 1
            if self._pb_depth == 0 and self._pb_attrs is not None:
                vol, pg = _extract_pagebreak_from_attrs(self._pb_attrs, "".join(self._pb_buf))
                if vol is not None or pg is not None:
                    self.events.append(("pagebreak", (vol, pg)))
                self._pb_attrs = None
                self._pb_buf = []
            return
        if self._active_tag == t:
            self._flush_active()


def _extract_chapter_events(raw_bytes: bytes) -> Tuple[Optional[str], List[Tuple[str, object]]]:
    """
    Parses a single XHTML chapter using BeautifulSoup (`lxml`) with explicit `soup.decompose()`
    in `finally`, or falls back to stdlib `HTMLParser` if `bs4` is not installed.
    """
    preprocessed = _preprocess_xhtml_bytes(raw_bytes)

    if _HAS_BS4:
        soup: Optional[BeautifulSoup] = None
        try:
            soup = BeautifulSoup(preprocessed, _BS_PARSER)
            title_text = (
                _clean_verbatim_text(soup.title.get_text(" ", strip=True))
                if soup.title is not None
                else None
            )
            for junk in soup(["script", "style", "noscript"]):
                junk.decompose()
            root = soup.body if soup.body is not None else soup
            events = list(_iter_dom_events(root))
            if not events:
                flat_text = _clean_verbatim_text(root.get_text(" ", strip=True))
                if flat_text:
                    events = [("block", flat_text)]
            return title_text, events
        finally:
            if soup is not None:
                soup.decompose()

    parser = _StdlibChapterEventParser()
    parser.feed(preprocessed)
    parser.close()
    parser._flush_active()
    return (parser.title_text or None), parser.events


def read_epub_metadata(epub_path: Path) -> EpubMetadata:
    """Reads OPF metadata from an EPUB archive without loading spine XHTML content."""
    with zipfile.ZipFile(epub_path, "r") as zf:
        opf_path = _find_opf_path(zf)
        meta, _, _ = _parse_opf_package(zf, opf_path)
        return meta


def stream_epub_entries(
    epub_path: Path,
    initial_volume: int = 1,
) -> Iterator[ParsedEntry]:
    """
    Streams biographical entries from an `.epub` archive one spine XHTML file at a time,
    explicitly decomposing each BeautifulSoup tree immediately after extracting its events.
    """
    with zipfile.ZipFile(epub_path, "r") as zf:
        zip_names = zf.namelist()
        exact_set = set(zip_names)
        decoded_map = {_normalize_zip_path(urllib.parse.unquote(n)): n for n in zip_names}
        lower_map = {_normalize_zip_path(urllib.parse.unquote(n)).lower(): n for n in zip_names}

        opf_path = _find_opf_path(zf)
        _, spine_members, toc_paths = _parse_opf_package(zf, opf_path)
        toc_volume_map = _parse_toc_volume_map(zf, toc_paths, exact_set, decoded_map, lower_map)

        current_volume = max(1, int(initial_volume))
        current_page = 1
        last_page = 0
        volume_switched_recently = False

        def _apply_page_update(det_vol: Optional[int], det_pg: Optional[int]) -> None:
            nonlocal current_volume, current_page, last_page, volume_switched_recently
            if det_vol is not None:
                if det_vol != current_volume:
                    current_volume = det_vol
                    last_page = 0
                if det_pg is not None:
                    current_page = det_pg
                    last_page = det_pg
                volume_switched_recently = False
            elif det_pg is not None:
                # Priority 3: Page-reset fallback (page resets to 1 after last_page > 10)
                if det_pg == 1 and last_page > 10 and not volume_switched_recently:
                    current_volume += 1
                    logger.debug(
                        "Page-reset fallback in '%s': page reset 1 after %d -> volume %d",
                        epub_path.name,
                        last_page,
                        current_volume,
                    )
                current_page = det_pg
                last_page = det_pg
                volume_switched_recently = False

        def _apply_volume_boundary(new_vol: int) -> None:
            nonlocal current_volume, last_page, volume_switched_recently
            if new_vol != current_volume:
                current_volume = new_vol
                last_page = 0
                volume_switched_recently = True

        for spine_idx, member_name in enumerate(spine_members, start=1):
            # Priority 2A: TOC volume boundary on entering spine file
            if member_name in toc_volume_map:
                _apply_volume_boundary(toc_volume_map[member_name])

            try:
                raw_bytes = zf.read(member_name)
                if not raw_bytes:
                    continue

                title_text, events = _extract_chapter_events(raw_bytes)
                if title_text:
                    title_vol = detect_volume_from_text(title_text)
                    if title_vol is not None:
                        _apply_volume_boundary(title_vol)

                chapter_entries: List[ParsedEntry] = []
                active_header: Optional[str] = None
                active_entry_no: Optional[str] = None
                active_body_parts: List[str] = []
                active_volume = current_volume
                active_page = current_page

                def _flush_entry() -> None:
                    nonlocal active_header, active_entry_no, active_body_parts
                    if not active_header:
                        active_body_parts = []
                        return

                    header_display = _clean_verbatim_text(active_header)
                    body_lines = [p for p in (_clean_verbatim_text(x) for x in active_body_parts) if p]
                    body_display = "\n".join(body_lines) if body_lines else header_display

                    header_norm = normalize_arabic(header_display)
                    body_norm = normalize_arabic(body_display)

                    if header_norm or body_norm:
                        tags = extract_grading_tags(body_display)
                        chapter_entries.append(
                            ParsedEntry(
                                volume=active_volume,
                                page_number=active_page,
                                entry_number=active_entry_no,
                                header_display=header_display,
                                body_display=body_display,
                                header_norm=header_norm,
                                body_norm=body_norm,
                                grading_tags_json=json.dumps(tags, ensure_ascii=False),
                            )
                        )

                    active_header = None
                    active_entry_no = None
                    active_body_parts = []

                for kind, payload in events:
                    if kind == "pagebreak":
                        det_vol, det_pg = payload  # type: ignore[misc]
                        _apply_page_update(det_vol, det_pg)
                        continue

                    text = str(payload)
                    if not text:
                        continue

                    # Priority 1: Inline/footer combined vol/page or strict page marker
                    det_vol, det_pg = detect_vol_page_marker(text, allow_standalone_number=False)
                    if det_vol is not None or det_pg is not None:
                        _apply_page_update(det_vol, det_pg)
                        if _is_pure_marker_text(text):
                            continue

                    # Priority 2B: Heading or short-line volume boundary
                    if kind == "heading" or len(text) <= 100:
                        heading_vol = detect_volume_from_text(text)
                        if heading_vol is not None and det_vol is None:
                            _apply_volume_boundary(heading_vol)
                            if _is_pure_volume_divider(text, heading_vol):
                                _flush_entry()
                                continue

                    # Numbered biography entry check
                    entry_no = _extract_entry_number(text) if len(text) <= 260 else None
                    is_entry_start = kind == "heading" or entry_no is not None

                    if is_entry_start:
                        _flush_entry()
                        active_header = text
                        active_entry_no = entry_no
                        active_volume = current_volume
                        active_page = current_page
                    else:
                        if active_header is None:
                            active_header = text[:180].strip()
                            active_entry_no = _extract_entry_number(active_header)
                            active_volume = current_volume
                            active_page = current_page
                            active_body_parts.append(text)
                        else:
                            active_body_parts.append(text)

                _flush_entry()

                for entry in chapter_entries:
                    yield entry

            except Exception as exc:
                logger.warning(
                    "Skipping malformed XHTML spine item #%d ('%s') in '%s': %s",
                    spine_idx,
                    member_name,
                    epub_path.name,
                    exc,
                )
                continue
