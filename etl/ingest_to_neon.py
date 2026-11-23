#!/usr/bin/env python3
"""
RawihGrading Offline EPUB-to-Neon PostgreSQL ETL Pipeline.

Designed for Google Colab or local execution:
- Parses classical Arabic Rijal `.epub` volumes using `ebooklib` and `BeautifulSoup`
  strictly in EPUB spine reading order.
- Extracts verbatim `heading_display`, `body_display`, `volume`, `page`, and `entry_no`.
- Enforces the Mandatory Anti-Hallucination Gate before insertion:
  collapses whitespace on both extracted text and raw chapter text and asserts
  that `heading_display` exists verbatim inside the source chapter.
- Normalizes `heading_norm` and `body_norm` using the shared deterministic Arabic normalizer.
- Bulk-inserts into Neon PostgreSQL via `psycopg` (v3) with idempotent `ON CONFLICT (ref_hash)` upsert.

Usage:
    export DATABASE_URL="postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require"
    python etl/ingest_to_neon.py --manifest etl/books_manifest.json --epub-dir ./epubs
"""
import argparse
import hashlib
import json
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from bs4 import BeautifulSoup, Tag
from ebooklib import ITEM_DOCUMENT, epub
import psycopg

# Ensure repository root is importable when executed from any working directory
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from backend.services.arabic_normalizer import normalize_arabic
except ImportError:
    _STRICT_DIACRITICS_TATWEEL = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640]")
    _STRICT_WHITESPACE = re.compile(r"\s+")
    _STRICT_CHAR_MAP = str.maketrans({
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
        "\u0622": "\u0627",  # آ -> ا
        "\u0671": "\u0627",  # ٱ -> ا
        "\u0649": "\u064A",  # ى -> ي
        "\u0629": "\u0647",  # ة -> ه
    })

    def normalize_arabic(text: Optional[str]) -> str:
        if not text:
            return ""
        stripped = _STRICT_DIACRITICS_TATWEEL.sub("", text)
        unified = stripped.translate(_STRICT_CHAR_MAP)
        return _STRICT_WHITESPACE.sub(" ", unified).strip()


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("rawihgrading.etl")

WHITESPACE_RE = re.compile(r"\s+")
ARABIC_INDIC_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Classical Shamela / EPUB page marker patterns
PAGE_MARKER_PATTERNS = [
    re.compile(r"[\[\(\{]\s*(?:ص|صفحة|صـ)\s*[:：\-]?\s*([0-9٠-٩۰-۹]+)\s*[\]\)\}]"),
    re.compile(r"\(\s*([0-9٠-٩۰-۹]+)\s*/\s*([0-9٠-٩۰-۹]+)\s*\)"),  # (vol/page)
    re.compile(r"(?:^|\s)ص\s*[:：]\s*([0-9٠-٩۰-۹]+)"),
]

# Entry number prefix patterns e.g. "1234 - محمد بن إسماعيل" or "(1234) محمد" or "١٢٣٤- ..."
ENTRY_NO_PATTERN = re.compile(
    r"^\s*[\[\(\{]?\s*([0-9٠-٩۰-۹]{1,6})\s*[\]\)\}]?\s*[-–—:.\u060C]\s*(.+)$"
)

HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")


@dataclass
class ExtractedNarratorRef:
    book_title: str
    edition: Optional[str]
    volume: str
    page: str
    entry_no: Optional[str]
    drive_url: Optional[str]
    heading_display: str
    heading_norm: str
    body_display: str
    body_norm: str
    ref_hash: str


def collapse_whitespace(text: str) -> str:
    return WHITESPACE_RE.sub(" ", (text or "")).strip()


def normalize_digits(value: str) -> str:
    return (value or "").translate(ARABIC_INDIC_MAP).strip()


def compute_ref_hash(
    book_title: str,
    volume: str,
    page: str,
    entry_no: Optional[str],
    heading_norm: str,
) -> str:
    payload = "|".join([
        collapse_whitespace(book_title),
        collapse_whitespace(volume),
        collapse_whitespace(page),
        collapse_whitespace(entry_no or ""),
        heading_norm,
    ])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_verbatim_in_chapter(heading_display: str, body_display: str, raw_chapter_text: str) -> bool:
    """
    Mandatory Anti-Hallucination Gate:
    Collapses whitespace on both extracted text and raw source chapter text and verifies
    that `heading_display` exists verbatim inside the source chapter (and `body_display`
    is non-empty and grounded in the chapter).
    """
    collapsed_chapter = collapse_whitespace(raw_chapter_text)
    collapsed_heading = collapse_whitespace(heading_display)
    collapsed_body = collapse_whitespace(body_display)

    if not collapsed_chapter or not collapsed_heading or not collapsed_body:
        return False
    if collapsed_heading not in collapsed_chapter:
        return False
    # Also verify each non-empty line/segment of body_display appears verbatim in source chapter
    for segment in [s.strip() for s in body_display.splitlines() if s.strip()]:
        if collapse_whitespace(segment) not in collapsed_chapter:
            return False
    return True


def _extract_page_marker(text: str, default_volume: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Detects printed volume/page markers from Shamela/classical EPUB markup.
    Returns (detected_volume_or_None, detected_page_or_None).
    """
    for idx, pattern in enumerate(PAGE_MARKER_PATTERNS):
        match = pattern.search(text)
        if not match:
            continue
        if idx == 1:  # (vol/page)
            vol = normalize_digits(match.group(1))
            pg = normalize_digits(match.group(2))
            return (vol or default_volume, pg)
        pg = normalize_digits(match.group(1))
        return (None, pg)
    return (None, None)


def _extract_entry_number(heading_text: str) -> Optional[str]:
    match = ENTRY_NO_PATTERN.match(heading_text)
    if match:
        return normalize_digits(match.group(1))
    return None


def _is_page_span(tag: Tag) -> bool:
    classes = " ".join(tag.get("class", [])).lower()
    tag_id = str(tag.get("id", "")).lower()
    epub_type = str(tag.get("epub:type", "")).lower()
    return (
        "page" in classes
        or "pagenum" in classes
        or "pagebreak" in epub_type
        or tag_id.startswith("page")
        or tag_id.startswith("p_")
    )


def parse_chapter_html(
    html_content: bytes,
    book_title: str,
    edition: Optional[str],
    default_volume: str,
    drive_url: Optional[str],
    chapter_index: int,
    last_known_page: str,
) -> Tuple[List[ExtractedNarratorRef], int, str]:
    """
    Parses a single EPUB spine XHTML document into verified `ExtractedNarratorRef` rows.
    Returns `(accepted_rows, rejected_count, updated_last_page)`.
    """
    soup = BeautifulSoup(html_content, "lxml")
    for non_content in soup(["script", "style", "noscript"]):
        non_content.decompose()

    root = soup.body if soup.body is not None else soup
    raw_chapter_text = root.get_text(" ", strip=True)
    if not raw_chapter_text:
        return [], 0, last_known_page

    current_page = last_known_page
    current_volume = default_volume

    # Check if the chapter starts with a page marker
    det_vol, det_pg = _extract_page_marker(raw_chapter_text[:200], default_volume)
    if det_pg:
        current_page = det_pg
        if det_vol:
            current_volume = det_vol

    entries_raw: List[Tuple[str, List[str], str, str]] = []
    active_heading: Optional[str] = None
    active_body_parts: List[str] = []
    active_volume = current_volume
    active_page = current_page

    def flush_current() -> None:
        nonlocal active_heading, active_body_parts
        if active_heading:
            body_chunks = active_body_parts if active_body_parts else [active_heading]
            entries_raw.append((active_heading, body_chunks, active_volume, active_page))
        active_heading = None
        active_body_parts = []

    block_tags = root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "li", "span"])
    seen_texts = set()

    for tag in block_tags:
        # Skip container divs that wrap other block elements to avoid duplicating child text
        if tag.name == "div" and tag.find(["h1", "h2", "h3", "h4", "h5", "h6", "p", "div"]):
            continue
        if tag.name == "span" and not _is_page_span(tag):
            continue

        text = collapse_whitespace(tag.get_text(" ", strip=True))
        if not text:
            continue

        # Detect explicit page-number spans
        if _is_page_span(tag):
            digits = re.search(r"([0-9٠-٩۰-۹]+)", text)
            if digits:
                current_page = normalize_digits(digits.group(1))
            continue

        det_vol, det_pg = _extract_page_marker(text, default_volume)
        if det_pg:
            current_page = det_pg
            if det_vol:
                current_volume = det_vol

        # Deduplicate nested tag text within the same chapter
        sig = (tag.name, text)
        if sig in seen_texts:
            continue
        seen_texts.add(sig)

        is_heading = tag.name in HEADING_TAGS or bool(ENTRY_NO_PATTERN.match(text) and len(text) <= 180)

        if is_heading:
            flush_current()
            active_heading = text
            active_volume = current_volume
            active_page = current_page
        else:
            if active_heading is None:
                # Chapter body before any explicit heading: use first sentence/line as heading
                active_heading = text[:160].strip()
                active_volume = current_volume
                active_page = current_page
                active_body_parts.append(text)
            else:
                active_body_parts.append(text)

    flush_current()

    # Fallback if HTML had flat text without block tags
    if not entries_raw and raw_chapter_text:
        first_line = collapse_whitespace(raw_chapter_text)[:160]
        entries_raw.append((first_line, [collapse_whitespace(raw_chapter_text)], current_volume, current_page))

    accepted: List[ExtractedNarratorRef] = []
    rejected = 0

    for heading_raw, body_parts, vol_str, page_str in entries_raw:
        heading_display = collapse_whitespace(heading_raw)
        body_display = "\n".join(collapse_whitespace(p) for p in body_parts if collapse_whitespace(p))

        # Mandatory Anti-Hallucination Gate
        if not verify_verbatim_in_chapter(heading_display, body_display, raw_chapter_text):
            rejected += 1
            logger.warning(
                "ANTI-HALLUCINATION GATE REJECTED row in '%s' vol=%s ch=%d heading=%r",
                book_title,
                vol_str,
                chapter_index,
                heading_display[:80],
            )
            continue

        heading_norm = normalize_arabic(heading_display)
        body_norm = normalize_arabic(body_display)
        if not heading_norm or not body_norm:
            rejected += 1
            continue

        resolved_page = page_str or str(chapter_index)
        entry_no = _extract_entry_number(heading_display)
        ref_hash = compute_ref_hash(
            book_title=book_title,
            volume=vol_str,
            page=resolved_page,
            entry_no=entry_no,
            heading_norm=heading_norm,
        )
        accepted.append(
            ExtractedNarratorRef(
                book_title=book_title,
                edition=edition,
                volume=vol_str,
                page=resolved_page,
                entry_no=entry_no,
                drive_url=drive_url,
                heading_display=heading_display,
                heading_norm=heading_norm,
                body_display=body_display,
                body_norm=body_norm,
                ref_hash=ref_hash,
            )
        )

    return accepted, rejected, current_page


def parse_epub_file(
    epub_path: Path,
    book_title: str,
    edition: Optional[str],
    volume: str,
    drive_url: Optional[str],
) -> Tuple[List[ExtractedNarratorRef], int]:
    """
    Reads an EPUB file in spine reading order and extracts all verified `narrator_refs`.
    """
    book = epub.read_epub(str(epub_path))
    all_rows: List[ExtractedNarratorRef] = []
    total_rejected = 0
    last_page = "1"

    # Traverse strictly in spine reading order
    spine_items = []
    for item_id, _linear in book.spine:
        item = book.get_item_with_id(item_id)
        if item is not None and item.get_type() == ITEM_DOCUMENT:
            spine_items.append(item)

    if not spine_items:
        spine_items = list(book.get_items_of_type(ITEM_DOCUMENT))

    for idx, item in enumerate(spine_items, start=1):
        rows, rejected, last_page = parse_chapter_html(
            html_content=item.get_content(),
            book_title=book_title,
            edition=edition,
            default_volume=str(volume),
            drive_url=drive_url,
            chapter_index=idx,
            last_known_page=last_page,
        )
        all_rows.extend(rows)
        total_rejected += rejected

    return all_rows, total_rejected


def ensure_neon_schema(conn: psycopg.Connection) -> None:
    """
    Applies `backend/sql/neon_search_schema.sql` idempotently before bulk loading.
    """
    schema_path = REPO_ROOT / "backend" / "sql" / "neon_search_schema.sql"
    if schema_path.exists():
        sql_ddl = schema_path.read_text(encoding="utf-8")
        with conn.cursor() as cur:
            cur.execute(sql_ddl)
        conn.commit()
    else:
        with conn.cursor() as cur:
            cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS narrator_refs (
                    id BIGSERIAL PRIMARY KEY,
                    narrator_id BIGINT,
                    book_title TEXT NOT NULL,
                    edition TEXT,
                    volume TEXT NOT NULL,
                    page TEXT NOT NULL,
                    entry_no TEXT,
                    drive_url TEXT,
                    heading_display TEXT NOT NULL,
                    heading_norm TEXT NOT NULL,
                    body_display TEXT NOT NULL,
                    body_norm TEXT NOT NULL,
                    ref_hash TEXT UNIQUE
                );
                CREATE INDEX IF NOT EXISTS idx_heading_trgm ON narrator_refs USING GIN (heading_norm gin_trgm_ops);
                CREATE INDEX IF NOT EXISTS idx_body_trgm ON narrator_refs USING GIN (body_norm gin_trgm_ops);
                """
            )
        conn.commit()


def bulk_upsert_refs(
    conn: psycopg.Connection,
    rows: Sequence[ExtractedNarratorRef],
    batch_size: int = 500,
) -> int:
    """
    Bulk-inserts extracted rows into Neon PostgreSQL `narrator_refs` with idempotent
    duplicate protection via `ON CONFLICT (ref_hash) DO UPDATE`.
    """
    if not rows:
        return 0

    upsert_sql = """
        INSERT INTO narrator_refs (
            narrator_id,
            book_title,
            edition,
            volume,
            page,
            entry_no,
            drive_url,
            heading_display,
            heading_norm,
            body_display,
            body_norm,
            ref_hash
        ) VALUES (
            NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (ref_hash) DO UPDATE SET
            edition = EXCLUDED.edition,
            drive_url = COALESCE(EXCLUDED.drive_url, narrator_refs.drive_url),
            heading_display = EXCLUDED.heading_display,
            body_display = EXCLUDED.body_display,
            body_norm = EXCLUDED.body_norm
    """

    # Deduplicate within the same batch by ref_hash to prevent PostgreSQL self-conflict
    deduped: Dict[str, ExtractedNarratorRef] = {}
    for row in rows:
        deduped[row.ref_hash] = row
    unique_rows = list(deduped.values())

    inserted_total = 0
    with conn.cursor() as cur:
        for i in range(0, len(unique_rows), batch_size):
            batch = unique_rows[i : i + batch_size]
            params = [
                (
                    r.book_title,
                    r.edition,
                    r.volume,
                    r.page,
                    r.entry_no,
                    r.drive_url,
                    r.heading_display,
                    r.heading_norm,
                    r.body_display,
                    r.body_norm,
                    r.ref_hash,
                )
                for r in batch
            ]
            cur.executemany(upsert_sql, params)
            inserted_total += len(batch)
        conn.commit()
    return inserted_total


def _normalize_psycopg_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    if url.startswith("postgresql+psycopg2://"):
        url = "postgresql://" + url[len("postgresql+psycopg2://"):]
    elif url.startswith("postgresql+psycopg://"):
        url = "postgresql://" + url[len("postgresql+psycopg://"):]
    elif url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


def _maybe_download_from_drive(drive_file_id: str, dest_path: Path) -> bool:
    if not drive_file_id or drive_file_id.startswith("REPLACE_WITH_"):
        return False
    try:
        import gdown  # type: ignore
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://drive.google.com/uc?id={drive_file_id}"
        gdown.download(url, str(dest_path), quiet=False)
        return dest_path.exists() and dest_path.stat().st_size > 0
    except Exception as exc:
        logger.error("Failed to download Drive file %s: %s", drive_file_id, exc)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest classical Arabic Rijal EPUB volumes into Neon PostgreSQL.")
    parser.add_argument("--manifest", default="etl/books_manifest.json", help="Path to books_manifest.json")
    parser.add_argument("--epub-dir", default="./epubs", help="Directory containing .epub files")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""), help="Neon PostgreSQL DATABASE_URL")
    parser.add_argument("--download-missing", action="store_true", help="Download missing EPUBs from Google Drive via gdown")
    parser.add_argument("--batch-size", type=int, default=500, help="Rows per bulk upsert batch")
    parser.add_argument("--dry-run", action="store_true", help="Parse and run Anti-Hallucination Gate without writing to DB")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.exists():
        logger.error("Manifest file not found: %s", manifest_path)
        sys.exit(1)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    books = manifest.get("books", [])
    if not books:
        logger.warning("No books defined in manifest %s", manifest_path)
        return

    epub_dir = Path(args.epub_dir)
    conn: Optional[psycopg.Connection] = None

    if not args.dry_run:
        if not args.database_url:
            logger.error("DATABASE_URL is required (pass --database-url or set DATABASE_URL env var).")
            sys.exit(1)
        conn = psycopg.connect(_normalize_psycopg_url(args.database_url))
        ensure_neon_schema(conn)

    grand_inserted = 0
    grand_rejected = 0

    try:
        for entry in books:
            book_title = entry["book_title"]
            volume = str(entry.get("volume", "1"))
            edition = entry.get("edition")
            drive_url = entry.get("drive_url")
            drive_file_id = entry.get("drive_file_id", "")
            filename = entry.get("epub_filename") or f"{drive_file_id}.epub"
            epub_path = epub_dir / filename

            if not epub_path.exists():
                if args.download_missing and _maybe_download_from_drive(drive_file_id, epub_path):
                    logger.info("Downloaded %s from Google Drive", epub_path.name)
                else:
                    logger.warning("Skipping missing EPUB file: %s (book='%s', vol=%s)", epub_path, book_title, volume)
                    continue

            logger.info("Parsing '%s' (Vol. %s) from %s ...", book_title, volume, epub_path)
            rows, rejected = parse_epub_file(
                epub_path=epub_path,
                book_title=book_title,
                edition=edition,
                volume=volume,
                drive_url=drive_url,
            )
            grand_rejected += rejected
            logger.info(
                "Parsed '%s' Vol. %s: %d verified entries, %d rejected by Anti-Hallucination Gate",
                book_title,
                volume,
                len(rows),
                rejected,
            )

            if not args.dry_run and conn is not None:
                upserted = bulk_upsert_refs(conn, rows, batch_size=args.batch_size)
                grand_inserted += upserted
                logger.info("Upserted %d rows into Neon PostgreSQL for '%s' Vol. %s", upserted, book_title, volume)
    finally:
        if conn is not None:
            conn.close()

    logger.info(
        "ETL complete. Total upserted: %d | Total rejected by Anti-Hallucination Gate: %d",
        grand_inserted,
        grand_rejected,
    )


if __name__ == "__main__":
    main()
