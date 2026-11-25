import hashlib
import html
import io
import logging
import re
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from backend.services.arabic_normalizer import ArabicTextNormalizer, normalize_arabic

logger = logging.getLogger("rawihgrading.epub_service")

# Regex to strip <script> and <style> blocks completely before tag removal
SCRIPT_STYLE_REGEX = re.compile(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", re.IGNORECASE | re.DOTALL)

# Regex to strip all HTML/XML tags
HTML_TAG_REGEX = re.compile(r"<[^>]+>")

# Invisible zero-width marks sometimes inserted by Shamela / Word exports
INVISIBLE_CHARS_REGEX = re.compile(r"[\u200B-\u200F\uFEFF]")

# Common printed page header/footer markers in Arabic classical books
# Matches: [ص: 123], [ص: ١٢٣], (ص: 123), [ص 123], صفحة 123, ص: 123
ARABIC_PRINTED_PAGE_REGEX = re.compile(
    r"(?:\[|\()?\s*ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+)\s*(?:\]|\))?",
    re.IGNORECASE
)

# Strict printed page marker for inline body scanning (must be bracketed or standalone on a line
# so cross-references like "انظر ص 12" never corrupt the current biography's printed page reference)
STRICT_PRINTED_PAGE_MARKER_REGEX = re.compile(
    r"(?:(?:\[|\()\s*ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+)\s*(?:\]|\))|^\s*ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+)\s*$)",
    re.IGNORECASE | re.MULTILINE
)

# Numbered narrator entry heading pattern (Shamela / classical Rijal editions):
# Examples: "4512 - مالك بن أنس", "١٢٣ - أبو هريرة", "[145] سفيان الثوري", "(12) شعبة بن الحجاج"
NUMBERED_ENTRY_HEADING_REGEX = re.compile(
    r"^\s*(?:\[|\()?\s*([0-9\u0660-\u0669]{1,6})\s*(?:\]|\))?\s*[-–—:\.\)]\s*(.+)$"
)

# EPUB 3 / HTML pagebreak patterns:
PAGEBREAK_TAG_REGEX = re.compile(
    r"""<(?:span|a|div|p)\b[^>]*(?:epub:type=["']pagebreak["']|class=["'][^"']*page(?:break|-number)?[^"']*["']|id=["'](?:page_?|p-?)([0-9\u0660-\u0669]+)["'])[^>]*>""",
    re.IGNORECASE
)

PAGE_ATTR_REGEX = re.compile(
    r"""(?:title|data-page|id)=["'](?:page_?|p-?)?([0-9\u0660-\u0669]+)["']""",
    re.IGNORECASE
)

# Chapter / biography heading tags: <h1>..<h3>, <span/p/div class="title">, <title>
HEADING_REGEX = re.compile(
    r"<h[1-6][^>]*>(.*?)</h[1-6]>|<title[^>]*>(.*?)</title>",
    re.IGNORECASE | re.DOTALL
)

# Shamela / classical EPUB biography title elements: <h1>..<h3> or class containing title/head/tarjama
SHAMELA_TITLE_ELEMENT_REGEX = re.compile(
    r"<(?P<tag>h[1-3]|span|p|div)\b(?P<attrs>[^>]*)>(?P<inner>.*?)</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)
TITLE_CLASS_ATTR_REGEX = re.compile(
    r"""class\s*=\s*["'][^"']*(?:title|heading|tarjama|narrator-head)[^"']*["']""",
    re.IGNORECASE,
)

# Block-level element splitter for detecting headings inside a chapter
HTML_BLOCK_SPLIT_REGEX = re.compile(
    r"(<h[1-6][^>]*>.*?</h[1-6]>|<p\b[^>]*>.*?</p>|<div\b[^>]*>.*?</div>|<li\b[^>]*>.*?</li>)",
    re.IGNORECASE | re.DOTALL,
)

# Eastern Arabic numerals to standard ASCII digits
ARABIC_INDIC_DIGITS = {
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9'
}


def parse_page_number_to_int(raw: str) -> Optional[int]:
    """
    Converts Arabic Indic or Western digit string to integer.
    """
    if not raw:
        return None
    cleaned = ""
    for ch in str(raw).strip():
        if ch in ARABIC_INDIC_DIGITS:
            cleaned += ARABIC_INDIC_DIGITS[ch]
        elif ch.isdigit():
            cleaned += ch
    try:
        return int(cleaned) if cleaned else None
    except ValueError:
        return None


def collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def verify_verbatim_in_source(heading_display: str, source_text: str) -> bool:
    """
    Mandatory Anti-Hallucination Gate:
    Verifies that `heading_display` appears verbatim inside the raw chapter/page text
    after collapsing whitespace.
    """
    h = collapse_whitespace(heading_display)
    src = collapse_whitespace(source_text)
    if not h or not src:
        return False
    return h in src


def clean_html_to_arabic_text(html_content: str) -> str:
    """
    Strips scripts/styles and HTML tags, decodes ALL HTML entities (named & numeric),
    removes invisible zero-width formatting characters, and normalizes line whitespace.
    """
    if not html_content:
        return ""
    text = SCRIPT_STYLE_REGEX.sub(" ", html_content)
    # Replace block/line break tags with newlines so narrator entries stay cleanly separated
    text = re.sub(r"</?(?:p|br|div|tr|li|h[1-6]|section|article)[^>]*>", "\n", text, flags=re.IGNORECASE)
    # Remove all remaining tags
    text = HTML_TAG_REGEX.sub(" ", text)
    # Decode named and numeric HTML entities (e.g. &nbsp;, &#1605;, &#x645;)
    text = html.unescape(text)
    text = text.replace("\u00A0", " ")
    text = INVISIBLE_CHARS_REGEX.sub("", text)
    text = unicodedata.normalize("NFC", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


@dataclass
class EpubMetadata:
    title: Optional[str] = None
    creator: Optional[str] = None
    language: Optional[str] = "ar"
    identifier: Optional[str] = None
    publisher: Optional[str] = None
    date: Optional[str] = None


@dataclass
class EpubPageData:
    page_index: int
    printed_page_number: Optional[int]
    chapter_title: Optional[str]
    text_arabic: str
    character_count: int
    searchable_text: str = ""
    detected_html_headings: List[str] = field(default_factory=list)


@dataclass
class EpubNarratorEntry:
    book_title: str
    volume: str
    page: str
    entry_no: Optional[str]
    heading_display: str
    heading_norm: str
    body_display: str
    body_norm: str
    ref_hash: str
    source_chapter: str = ""
    epub_page: str = ""
    printed_page: Optional[str] = None

    @property
    def header_display(self) -> str:
        return self.heading_display

    @property
    def header_norm(self) -> str:
        return self.heading_norm

    @property
    def page_number(self) -> str:
        return self.page

    @property
    def entry_number(self) -> Optional[str]:
        return self.entry_no


@dataclass
class EpubExtractionReport:
    status: str  # "ACCEPTED" or "REJECTED"
    total_pages: int
    chapters_detected: List[str]
    total_arabic_characters: int
    overall_arabic_ratio: float
    metadata: EpubMetadata
    pages: List[EpubPageData]
    rejection_reasons: List[str] = field(default_factory=list)


class EpubService:
    """
    Pure Python EPUB parser for the RawihGrading Search Engine.
    - EPUB is the EXCLUSIVE source for text extraction, indexing, and narrator search.
    - Extracts Arabic text, chapter headings, and original printed page numbers.
    - Preserves chapter boundaries and physical printed page annotations.
    - Never fabricates text or page numbers.
    """

    @classmethod
    def validate_and_extract_epub(
        cls,
        epub_bytes: bytes,
        manual_title: Optional[str] = None,
        manual_author: Optional[str] = None,
    ) -> EpubExtractionReport:
        """
        Parses an EPUB byte stream, extracting metadata, chapters, printed page breaks,
        and Arabic text.
        """
        if not epub_bytes or len(epub_bytes) < 50:
            return EpubExtractionReport(
                status="REJECTED",
                total_pages=0,
                chapters_detected=[],
                total_arabic_characters=0,
                overall_arabic_ratio=0.0,
                metadata=EpubMetadata(title=manual_title, creator=manual_author),
                pages=[],
                rejection_reasons=["EPUB byte stream is empty or corrupt."]
            )

        try:
            zf = zipfile.ZipFile(io.BytesIO(epub_bytes))
        except zipfile.BadZipFile:
            return EpubExtractionReport(
                status="REJECTED",
                total_pages=0,
                chapters_detected=[],
                total_arabic_characters=0,
                overall_arabic_ratio=0.0,
                metadata=EpubMetadata(title=manual_title, creator=manual_author),
                pages=[],
                rejection_reasons=["File is not a valid EPUB zip archive."]
            )

        # 1. Locate OPF file via META-INF/container.xml
        opf_path = cls._find_opf_path(zf)
        if not opf_path or opf_path not in zf.namelist():
            return EpubExtractionReport(
                status="REJECTED",
                total_pages=0,
                chapters_detected=[],
                total_arabic_characters=0,
                overall_arabic_ratio=0.0,
                metadata=EpubMetadata(title=manual_title, creator=manual_author),
                pages=[],
                rejection_reasons=["Invalid EPUB: META-INF/container.xml rootfile missing."]
            )

        # 2. Parse OPF package for metadata, manifest, and spine
        opf_xml = zf.read(opf_path).decode("utf-8", errors="replace")
        epub_meta, spine_files = cls._parse_opf(opf_xml, opf_path)

        # Allow manually supplied title and author to take precedence
        if manual_title and manual_title.strip():
            epub_meta.title = manual_title.strip()
        if manual_author and manual_author.strip():
            epub_meta.creator = manual_author.strip()

        # 3. Extract chapters and pagebreaks
        chapters_detected: List[str] = []
        extracted_pages: List[EpubPageData] = []
        page_seq = 1
        current_printed_page: Optional[int] = None
        total_arabic_chars = 0
        total_chars = 0

        # Build lookup maps for zip members (exact, URL-decoded, and lowercased)
        zip_names = zf.namelist()
        zip_exact = set(zip_names)
        zip_decoded = {urllib.parse.unquote(name): name for name in zip_names}
        zip_lower = {urllib.parse.unquote(name).lower(): name for name in zip_names}

        for file_path in spine_files:
            resolved_member = None
            if file_path in zip_exact:
                resolved_member = file_path
            elif file_path in zip_decoded:
                resolved_member = zip_decoded[file_path]
            elif urllib.parse.unquote(file_path) in zip_exact:
                resolved_member = urllib.parse.unquote(file_path)
            elif urllib.parse.unquote(file_path).lower() in zip_lower:
                resolved_member = zip_lower[urllib.parse.unquote(file_path).lower()]

            if not resolved_member:
                continue
            html_raw = zf.read(resolved_member).decode("utf-8", errors="replace")
            chapter_title = cls._extract_chapter_title(html_raw) or f"Section {len(chapters_detected) + 1}"
            if chapter_title not in chapters_detected:
                chapters_detected.append(chapter_title)

            # Segment file by pagebreaks or process as page segments
            segments = cls._segment_html_by_pagebreaks(html_raw, default_chapter=chapter_title)

            for seg_page_num, seg_chapter, seg_html in segments:
                clean_text = clean_html_to_arabic_text(seg_html)
                if not clean_text:
                    continue

                if seg_page_num is not None:
                    current_printed_page = seg_page_num
                else:
                    # Only update printed page from strict bracketed/standalone markers (never cross-refs like "انظر ص 12")
                    inline_match = STRICT_PRINTED_PAGE_MARKER_REGEX.search(clean_text)
                    if inline_match:
                        raw_num = inline_match.group(1) or inline_match.group(2)
                        detected_num = parse_page_number_to_int(raw_num or "")
                        if detected_num is not None:
                            current_printed_page = detected_num

                ar_chars = len(re.findall(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", clean_text))
                total_arabic_chars += ar_chars
                total_chars += len(clean_text)

                norm_text = normalize_arabic(clean_text)
                html_headings = cls._extract_html_biography_headings(seg_html)

                page_data = EpubPageData(
                    page_index=page_seq,
                    printed_page_number=current_printed_page,
                    chapter_title=seg_chapter or chapter_title,
                    text_arabic=clean_text,
                    character_count=len(clean_text),
                    searchable_text=norm_text,
                    detected_html_headings=html_headings,
                )
                extracted_pages.append(page_data)
                page_seq += 1

        if not extracted_pages:
            return EpubExtractionReport(
                status="REJECTED",
                total_pages=0,
                chapters_detected=chapters_detected,
                total_arabic_characters=0,
                overall_arabic_ratio=0.0,
                metadata=epub_meta,
                pages=[],
                rejection_reasons=["EPUB contains no readable text content in spine items."]
            )

        ratio = (total_arabic_chars / total_chars) if total_chars > 0 else 0.0
        if ratio < 0.20 and total_arabic_chars < 50:
            return EpubExtractionReport(
                status="REJECTED",
                total_pages=len(extracted_pages),
                chapters_detected=chapters_detected,
                total_arabic_characters=total_arabic_chars,
                overall_arabic_ratio=ratio,
                metadata=epub_meta,
                pages=extracted_pages,
                rejection_reasons=[f"EPUB content does not appear to be Arabic (Arabic ratio: {ratio:.1%})."]
            )

        return EpubExtractionReport(
            status="ACCEPTED",
            total_pages=len(extracted_pages),
            chapters_detected=chapters_detected,
            total_arabic_characters=total_arabic_chars,
            overall_arabic_ratio=ratio,
            metadata=epub_meta,
            pages=extracted_pages,
        )

    @classmethod
    def _find_opf_path(cls, zf: zipfile.ZipFile) -> Optional[str]:
        if "META-INF/container.xml" not in zf.namelist():
            return None
        try:
            container_xml = zf.read("META-INF/container.xml")
            root = ET.fromstring(container_xml)
            for elem in root.iter():
                if elem.tag.endswith("rootfile"):
                    return elem.attrib.get("full-path")
        except Exception as exc:
            logger.warning("Error reading container.xml: %s", exc)
        return None

    @classmethod
    def _parse_opf(cls, opf_xml: str, opf_path: str) -> Tuple[EpubMetadata, List[str]]:
        opf_dir = ""
        if "/" in opf_path:
            opf_dir = opf_path.rsplit("/", 1)[0] + "/"

        meta = EpubMetadata()
        manifest: Dict[str, str] = {}
        spine_ids: List[str] = []

        try:
            root = ET.fromstring(opf_xml)
            for elem in root.iter():
                tag_lower = elem.tag.lower()
                if tag_lower.endswith("title") and elem.text and not meta.title:
                    meta.title = elem.text.strip()
                elif tag_lower.endswith("creator") and elem.text and not meta.creator:
                    meta.creator = elem.text.strip()
                elif tag_lower.endswith("language") and elem.text:
                    meta.language = elem.text.strip()
                elif tag_lower.endswith("identifier") and elem.text and not meta.identifier:
                    meta.identifier = elem.text.strip()
                elif tag_lower.endswith("publisher") and elem.text and not meta.publisher:
                    meta.publisher = elem.text.strip()
                elif tag_lower.endswith("item") and "id" in elem.attrib and "href" in elem.attrib:
                    media_type = elem.attrib.get("media-type", "").lower()
                    if "xhtml" in media_type or "html" in media_type or "xml" in media_type:
                        manifest[elem.attrib["id"]] = elem.attrib["href"]
                elif tag_lower.endswith("itemref") and "idref" in elem.attrib:
                    spine_ids.append(elem.attrib["idref"])
        except Exception as exc:
            logger.warning("XML parsing error in OPF: %s. Using regex fallback.", exc)
            # Regex fallback
            title_m = re.search(r"<dc:title[^>]*>(.*?)</dc:title>", opf_xml, re.IGNORECASE)
            if title_m: meta.title = title_m.group(1).strip()
            creator_m = re.search(r"<dc:creator[^>]*>(.*?)</dc:creator>", opf_xml, re.IGNORECASE)
            if creator_m: meta.creator = creator_m.group(1).strip()
            for m in re.finditer(r'<item\b[^>]*id=["\']([^"\']+)["\'][^>]*href=["\']([^"\']+)["\']', opf_xml, re.IGNORECASE):
                manifest[m.group(1)] = m.group(2)
            for m in re.finditer(r'<itemref\b[^>]*idref=["\']([^"\']+)["\']', opf_xml, re.IGNORECASE):
                spine_ids.append(m.group(1))

        spine_files: List[str] = []
        for idref in spine_ids:
            if idref in manifest:
                href = urllib.parse.unquote(manifest[idref].split("#", 1)[0])
                full_path = opf_dir + href if opf_dir and not href.startswith("/") else href
                normalized_path = cls._normalize_zip_path(full_path)
                spine_files.append(normalized_path)

        # Fallback: if spine was empty, take all manifest html files in sorted order
        if not spine_files:
            for raw_href in sorted(manifest.values()):
                href = urllib.parse.unquote(raw_href.split("#", 1)[0])
                full_path = opf_dir + href if opf_dir and not href.startswith("/") else href
                spine_files.append(cls._normalize_zip_path(full_path))

        return meta, spine_files

    @classmethod
    def _normalize_zip_path(cls, path: str) -> str:
        parts = []
        for p in path.replace("\\", "/").split("/"):
            if p == "..":
                if parts: parts.pop()
            elif p and p != ".":
                parts.append(p)
        return "/".join(parts)

    @classmethod
    def _extract_chapter_title(cls, html_content: str) -> Optional[str]:
        for match in HEADING_REGEX.finditer(html_content):
            val = match.group(1) or match.group(2)
            if val:
                cleaned = html.unescape(HTML_TAG_REGEX.sub("", val)).strip()
                cleaned = INVISIBLE_CHARS_REGEX.sub("", cleaned)
                if cleaned and len(cleaned) < 200:
                    return cleaned
        return None

    @classmethod
    def _extract_html_biography_headings(cls, html_segment: str) -> List[str]:
        """
        Detects Shamela/classical EPUB biography headings wrapped in <h1>..<h3> or
        <span/p/div class="...title..."> tags (including nested `<p><span class="title">`)
        without altering verbatim Arabic text.
        """
        if not html_segment:
            return []
        headings: List[str] = []
        seen = set()

        def _collect(raw_inner: str) -> None:
            cleaned = collapse_whitespace(
                INVISIBLE_CHARS_REGEX.sub("", html.unescape(HTML_TAG_REGEX.sub(" ", raw_inner)))
            )
            if cleaned and len(cleaned) <= 220 and re.search(r"[\u0600-\u06FF]", cleaned):
                if cleaned not in seen:
                    seen.add(cleaned)
                    headings.append(cleaned)

        # 1. Explicit HTML heading tags <h1>..<h3>
        for match in re.finditer(r"<(h[1-3])\b[^>]*>(.*?)</\1>", html_segment, flags=re.IGNORECASE | re.DOTALL):
            _collect(match.group(2) or "")

        # 2. Shamela title-classed elements (matches <span class="title"> even when nested inside <p>/<div>)
        for match in re.finditer(
            r"<(span|p|div)\b[^>]*\bclass\s*=\s*[\"'][^\"']*\b(?:title|head|heading|tarjama|narrator-title)\b[^\"']*[\"'][^>]*>(.*?)</\1>",
            html_segment,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            _collect(match.group(2) or "")

        return headings

    @classmethod
    def _segment_html_by_pagebreaks(
        cls,
        html_content: str,
        default_chapter: Optional[str] = None
    ) -> List[Tuple[Optional[int], Optional[str], str]]:
        """
        Splits an HTML chapter document into segments based on pagebreak elements
        or paragraph chunks if no pagebreaks exist.
        Returns list of (printed_page_number, chapter_title, html_content).
        """
        # Search for pagebreak tags
        matches = list(PAGEBREAK_TAG_REGEX.finditer(html_content))
        if not matches:
            # Check if strict bracketed/standalone [ص: 123] markers exist (ignoring inline cross-refs like "انظر ص 12")
            inline_matches = list(STRICT_PRINTED_PAGE_MARKER_REGEX.finditer(html_content))
            if inline_matches:
                segments = []
                last_idx = 0
                current_page: Optional[int] = None
                for im in inline_matches:
                    start_idx = im.start()
                    if start_idx > last_idx:
                        chunk = html_content[last_idx:start_idx]
                        if chunk.strip():
                            segments.append((current_page, default_chapter, chunk))
                    raw_num = im.group(1) or im.group(2)
                    current_page = parse_page_number_to_int(raw_num or "")
                    last_idx = im.end()
                if last_idx < len(html_content):
                    chunk = html_content[last_idx:]
                    if chunk.strip():
                        segments.append((current_page, default_chapter, chunk))
                return segments or [(None, default_chapter, html_content)]

            # If no page breaks and document is very large, split into ~2000-character chunks
            clean_length = len(clean_html_to_arabic_text(html_content))
            if clean_length > 3500:
                paragraphs = re.split(r"(</p>|<br\s*/?>|\n\n+)", html_content, flags=re.IGNORECASE)
                chunks = []
                cur_chunk: List[str] = []
                cur_len = 0
                for p in paragraphs:
                    cur_chunk.append(p)
                    cur_len += len(p)
                    if cur_len > 2500:
                        chunks.append((None, default_chapter, "".join(cur_chunk)))
                        cur_chunk = []
                        cur_len = 0
                if cur_chunk:
                    chunks.append((None, default_chapter, "".join(cur_chunk)))
                return chunks

            return [(None, default_chapter, html_content)]

        segments = []
        last_idx = 0
        current_page: Optional[int] = None

        for match in matches:
            start_idx = match.start()
            if start_idx > last_idx:
                chunk = html_content[last_idx:start_idx]
                if chunk.strip():
                    segments.append((current_page, default_chapter, chunk))

            # Extract page number attribute
            tag_text = match.group(0)
            page_attr_m = PAGE_ATTR_REGEX.search(tag_text)
            if page_attr_m:
                current_page = parse_page_number_to_int(page_attr_m.group(1))
            else:
                current_page = None
            last_idx = match.end()

        if last_idx < len(html_content):
            chunk = html_content[last_idx:]
            if chunk.strip():
                segments.append((current_page, default_chapter, chunk))

        return segments or [(None, default_chapter, html_content)]

    @classmethod
    def extract_narrator_entries(
        cls,
        report: EpubExtractionReport,
        book_title: str,
        volume: str = "1",
    ) -> Tuple[List[EpubNarratorEntry], int]:
        """
        Extracts structured verbatim narrator biography entries from an `EpubExtractionReport`
        suitable for direct bulk-insertion into Neon PostgreSQL `narrator_refs`.

        Features:
        - Detects Shamela / classical numbered narrator headings (`4512 - مالك بن أنس`,
          `١٢٣ - أبو هريرة`, `[145] سفيان الثوري`) within each page/chapter.
        - Falls back cleanly to chapter/first-line verbatim headings when a page has no
          numbered headings so ZERO valid EPUB pages are ever silently lost.
        - Enforces the mandatory Anti-Hallucination Gate: every `heading_display` must exist
          verbatim in the source page text after whitespace collapse.
        - Produces deterministic `ref_hash` for idempotent upsert/deduplication.
        """
        entries: List[EpubNarratorEntry] = []
        rejected = 0
        seen_hashes = set()
        clean_book_title = book_title.strip()
        clean_volume = str(volume).strip() or "1"

        def _make_ref_hash(page_str: str, entry_no: Optional[str], heading_norm: str, body_norm: str, idx: int) -> str:
            payload = f"{clean_book_title}|{clean_volume}|{page_str}|{entry_no or ''}|{heading_norm}|{body_norm[:200]}|{idx}"
            return hashlib.sha256(payload.encode("utf-8")).hexdigest()

        def _emit(
            page_str: str,
            epub_page_str: str,
            printed_page_str: Optional[str],
            entry_no: Optional[str],
            heading_display: str,
            body_display: str,
            source_text: str,
            chapter_label: str,
        ) -> None:
            nonlocal rejected
            h_disp = collapse_whitespace(heading_display)
            b_disp = body_display.strip()
            if not h_disp or not b_disp:
                return
            if not verify_verbatim_in_source(h_disp, source_text):
                rejected += 1
                logger.warning("Rejected entry failing verbatim gate: %r", h_disp[:80])
                return

            h_norm = normalize_arabic(h_disp)
            b_norm = normalize_arabic(b_disp)
            if not h_norm and not b_norm:
                return

            rhash = _make_ref_hash(page_str, entry_no, h_norm, b_norm, len(entries))
            if rhash in seen_hashes:
                return
            seen_hashes.add(rhash)

            entries.append(
                EpubNarratorEntry(
                    book_title=clean_book_title,
                    volume=clean_volume,
                    page=page_str,
                    entry_no=entry_no,
                    heading_display=h_disp,
                    heading_norm=h_norm,
                    body_display=b_disp,
                    body_norm=b_norm,
                    ref_hash=rhash,
                    source_chapter=chapter_label,
                    epub_page=epub_page_str,
                    printed_page=printed_page_str,
                )
            )

        for page_data in report.pages:
            raw_text = (page_data.text_arabic or "").strip()
            if not raw_text:
                continue

            epub_page_str = str(page_data.page_index)
            printed_page_str = (
                str(page_data.printed_page_number)
                if page_data.printed_page_number is not None
                else None
            )
            page_str = printed_page_str if printed_page_str is not None else epub_page_str
            chapter_label = (page_data.chapter_title or "").strip()
            lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
            if not lines:
                continue

            # Detect numbered biographical entries AND explicit Shamela HTML title headings
            html_heading_set = {collapse_whitespace(h) for h in (page_data.detected_html_headings or []) if h}
            entry_starts: List[Tuple[int, Optional[str], str]] = []
            for idx, line in enumerate(lines):
                m = NUMBERED_ENTRY_HEADING_REGEX.match(line)
                if m and len(line) <= 220:
                    entry_num_int = parse_page_number_to_int(m.group(1))
                    heading_part = m.group(2).strip()
                    # Ensure heading part contains Arabic letters (not just page numbers or footnotes)
                    if heading_part and re.search(r"[\u0600-\u06FF]", heading_part):
                        entry_starts.append(
                            (idx, str(entry_num_int) if entry_num_int is not None else m.group(1), line)
                        )
                        continue
                collapsed_line = collapse_whitespace(line)
                if collapsed_line in html_heading_set and len(collapsed_line) <= 220:
                    entry_starts.append((idx, None, line))

            if entry_starts:
                # Preserve any preface lines before the first detected entry on the page
                first_idx = entry_starts[0][0]
                if first_idx > 0:
                    preface_lines = lines[:first_idx]
                    preface_heading = (
                        chapter_label
                        if (chapter_label and verify_verbatim_in_source(chapter_label, raw_text))
                        else preface_lines[0][:200]
                    )
                    _emit(
                        page_str=page_str,
                        epub_page_str=epub_page_str,
                        printed_page_str=printed_page_str,
                        entry_no=None,
                        heading_display=preface_heading,
                        body_display="\n".join(preface_lines),
                        source_text=raw_text,
                        chapter_label=chapter_label,
                    )

                for pos, (start_line_idx, parsed_entry_no, raw_heading_line) in enumerate(entry_starts):
                    end_line_idx = entry_starts[pos + 1][0] if (pos + 1) < len(entry_starts) else len(lines)
                    block_lines = lines[start_line_idx:end_line_idx]
                    # Separate body lines cleanly from header when body paragraphs follow the heading
                    body_only_lines = block_lines[1:] if len(block_lines) > 1 else block_lines
                    block_body = "\n".join(body_only_lines)
                    _emit(
                        page_str=page_str,
                        epub_page_str=epub_page_str,
                        printed_page_str=printed_page_str,
                        entry_no=parsed_entry_no,
                        heading_display=raw_heading_line,
                        body_display=block_body,
                        source_text=raw_text,
                        chapter_label=chapter_label,
                    )
            else:
                # Fallback: index entire page with verbatim chapter heading or first line
                if chapter_label and verify_verbatim_in_source(chapter_label, raw_text):
                    heading_choice = chapter_label
                else:
                    heading_choice = lines[0][:200]
                _emit(
                    page_str=page_str,
                    epub_page_str=epub_page_str,
                    printed_page_str=printed_page_str,
                    entry_no=None,
                    heading_display=heading_choice,
                    body_display=raw_text,
                    source_text=raw_text,
                    chapter_label=chapter_label,
                )

        return entries, rejected
