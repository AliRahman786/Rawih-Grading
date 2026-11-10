import io
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from backend.services.arabic_normalizer import ArabicTextNormalizer

logger = logging.getLogger("rawihgrading.epub_service")

# Regex to strip all HTML/XML tags
HTML_TAG_REGEX = re.compile(r"<[^>]+>")

# Common printed page header/footer markers in Arabic classical books
# Matches: [ص: 123], [ص: ١٢٣], (ص: 123), [ص 123], صفحة 123, ص: 123
ARABIC_PRINTED_PAGE_REGEX = re.compile(
    r"(?:\[|\()?\s*ص(?:فحة)?\s*[:\.]?\s*([0-9\u0660-\u0669]+)\s*(?:\]|\))?",
    re.IGNORECASE
)

# EPUB 3 / HTML pagebreak patterns:
# 1. <span epub:type="pagebreak" id="page145" title="145"/>
# 2. <a epub:type="pagebreak" title="145"/>
# 3. <span class="page" title="145"/> or data-page="145"
# 4. <a id="p145"/> or <span id="page_145"/>
PAGEBREAK_TAG_REGEX = re.compile(
    r"""<(?:span|a|div|p)\b[^>]*(?:epub:type=["']pagebreak["']|class=["'][^"']*page(?:break|-number)?[^"']*["']|id=["'](?:page_?|p-?)([0-9\u0660-\u0669]+)["'])[^>]*>""",
    re.IGNORECASE
)

PAGE_ATTR_REGEX = re.compile(
    r"""(?:title|data-page|id)=["'](?:page_?|p-?)?([0-9\u0660-\u0669]+)["']""",
    re.IGNORECASE
)

# Chapter heading tags: <h1>...</h1>, <h2>...</h2>, <h3>...</h3>, <title>...</title>
HEADING_REGEX = re.compile(
    r"<h[1-3][^>]*>(.*?)</h[1-3]>|<title[^>]*>(.*?)</title>",
    re.IGNORECASE | re.DOTALL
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


def clean_html_to_arabic_text(html_content: str) -> str:
    """
    Strips HTML tags, collapses excessive whitespace, and decodes standard entities.
    """
    if not html_content:
        return ""
    # Replace breaks and paragraphs with newlines
    text = re.sub(r"<(?:p|br|div|tr|li)[^>]*>", "\n", html_content, flags=re.IGNORECASE)
    # Remove all remaining tags
    text = HTML_TAG_REGEX.sub(" ", text)
    # Decode common HTML entities
    text = (
        text.replace("&nbsp;", " ")
        .replace("&amp;", "&")
        .replace("&quot;", '"')
        .replace("&apos;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )
    # Clean whitespace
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

        for file_path in spine_files:
            if file_path not in zf.namelist():
                continue
            html_raw = zf.read(file_path).decode("utf-8", errors="replace")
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
                elif current_printed_page is not None:
                    # Increment printed page number when moving across natural page boundaries
                    current_printed_page += 1

                # Check for inline Arabic printed page markers like [ص: 145]
                inline_match = ARABIC_PRINTED_PAGE_REGEX.search(clean_text)
                if inline_match:
                    detected_num = parse_page_number_to_int(inline_match.group(1))
                    if detected_num is not None:
                        current_printed_page = detected_num

                ar_chars = len(re.findall(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]", clean_text))
                total_arabic_chars += ar_chars
                total_chars += len(clean_text)

                norm_text = ArabicTextNormalizer.normalize_arabic(clean_text)

                page_data = EpubPageData(
                    page_index=page_seq,
                    printed_page_number=current_printed_page,
                    chapter_title=seg_chapter or chapter_title,
                    text_arabic=clean_text,
                    character_count=len(clean_text),
                    searchable_text=norm_text,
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
                href = manifest[idref]
                full_path = opf_dir + href if opf_dir and not href.startswith("/") else href
                # Normalize relative paths like OEBPS/../OEBPS/
                normalized_path = cls._normalize_zip_path(full_path)
                spine_files.append(normalized_path)

        # Fallback: if spine was empty, take all manifest html files in sorted order
        if not spine_files:
            for href in sorted(manifest.values()):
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
                cleaned = HTML_TAG_REGEX.sub("", val).strip()
                if cleaned and len(cleaned) < 150:
                    return cleaned
        return None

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
            # Check if inline [ص: 123] markers exist
            inline_matches = list(ARABIC_PRINTED_PAGE_REGEX.finditer(html_content))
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
                    current_page = parse_page_number_to_int(im.group(1))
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
