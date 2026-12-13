#!/usr/bin/env python3
"""
Standalone Offline SQLite FTS5 Indexer for RawihGrading.

Ingests local or Google Drive classical Arabic Rijal `.epub` volumes via the streaming
parser (`etl.epub_parser`) and produces an Android-safe, read-only SQLite FTS5 database
compatible with `androidx.sqlite:sqlite-bundled` (`OPEN_READONLY`), plus gzip level-9
compressed bundle and SHA-256 verified `manifest.json`.

Usage:
    python -m etl.build_fts5_db --input-dir etl/input_epubs --output-dir dist --version index-v1
    python -m etl.build_fts5_db --input-dir etl/input_epubs --gdrive-folder-id <ID> --manifest etl/books_manifest.json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import logging
import os
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from etl.arabic_utils import to_western_digits
from etl.epub_parser import read_epub_metadata, stream_epub_entries

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("rawihgrading.build_fts5_db")

SCHEMA_VERSION = 1
DB_FILENAME = "rawih_index.sqlite"
GZIP_FILENAME = "rawih_index.sqlite.gz"
MANIFEST_FILENAME = "manifest.json"
BATCH_SIZE = 500
IO_CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming chunks for hashing & gzip

_DRIVE_FOLDER_MIME = "application/vnd.google-apps.folder"
_DRIVE_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]

_FILENAME_VOLUME_HINT_RE = re.compile(
    r"(?:[_\-\s\.]|^)(?:vol(?:ume)?|v|جـ?)[_\-\s\.]?(\d{1,2})(?:[_\-\s\.]|$)",
    re.IGNORECASE,
)


@dataclass
class BookSpec:
    slug: str
    title: str
    author: Optional[str] = None
    edition: Optional[str] = None
    initial_volume: int = 1


@dataclass
class VolumeStats:
    min_page: Optional[int] = None
    max_page: Optional[int] = None
    total_entries: int = 0

    def record(self, page_number: int) -> None:
        self.total_entries += 1
        if self.min_page is None or page_number < self.min_page:
            self.min_page = page_number
        if self.max_page is None or page_number > self.max_page:
            self.max_page = page_number


def verify_sqlite_fts5_support() -> str:
    """Verifies that SQLite FTS5 is compiled into Python's sqlite3 engine."""
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE _fts5_probe USING fts5(content, tokenize='unicode61');")
        conn.execute("INSERT INTO _fts5_probe(content) VALUES ('مالك بن انس');")
        hit = conn.execute(
            "SELECT count(*) FROM _fts5_probe WHERE _fts5_probe MATCH '\"مالك بن انس\"';"
        ).fetchone()
        if not hit or hit[0] != 1:
            raise RuntimeError("SQLite FTS5 probe query returned unexpected result.")
        return sqlite3.sqlite_version
    except sqlite3.OperationalError as exc:
        raise RuntimeError(
            f"Python sqlite3 ({sqlite3.sqlite_version}) does not have FTS5 enabled: {exc}"
        ) from exc
    finally:
        conn.close()


def _sanitize_slug(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    if cleaned:
        return cleaned[:80]
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"book_{digest}"


def _clean_filename_title(epub_path: Path) -> str:
    stem = epub_path.stem
    stem = re.sub(r"[_\-]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return stem or epub_path.name


def _detect_filename_volume_hint(epub_path: Path) -> int:
    western_stem = to_western_digits(epub_path.stem)
    match = _FILENAME_VOLUME_HINT_RE.search(western_stem)
    if match:
        val = int(match.group(1))
        if 1 <= val <= 60:
            return val
    return 1


def load_books_manifest(manifest_path: Optional[Path]) -> Dict[str, BookSpec]:
    """
    Loads an optional `books_manifest.json` mapping exact filenames to canonical
    `slug`, `title`, `author`, `edition`. Supports:
      1. Dict keyed by filename under `"books"`: `{"books": {"file.epub": {...}}}`
      2. List of entries under `"books"`: `{"books": [{"filename": "file.epub", ...}]}`
         (also compatible with legacy `"epub_filename"` / `"book_title"` keys)
      3. Top-level dict keyed by filename: `{"file.epub": {...}}`
    """
    if manifest_path is None:
        return {}
    if not manifest_path.exists():
        logger.warning("Manifest file not found at '%s'; continuing with auto-detected metadata.", manifest_path)
        return {}

    raw_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    mapping: Dict[str, BookSpec] = {}

    def _parse_item(filename: str, item: Dict[str, Any]) -> None:
        fname = str(filename).strip()
        if not fname:
            return
        title = str(item.get("title") or item.get("book_title") or "").strip()
        if not title:
            title = _clean_filename_title(Path(fname))
        slug_raw = str(item.get("slug") or "").strip()
        slug = _sanitize_slug(slug_raw) if slug_raw else _sanitize_slug(Path(fname).stem)
        author_val = item.get("author")
        edition_val = item.get("edition")
        vol_raw = item.get("volume") or item.get("initial_volume")
        initial_vol = 1
        if vol_raw is not None:
            digits = re.sub(r"\D+", "", to_western_digits(str(vol_raw)))
            if digits:
                parsed_v = int(digits)
                if 1 <= parsed_v <= 60:
                    initial_vol = parsed_v

        mapping[fname] = BookSpec(
            slug=slug,
            title=title,
            author=str(author_val).strip() if author_val else None,
            edition=str(edition_val).strip() if edition_val else None,
            initial_volume=initial_vol,
        )

    if isinstance(raw_data, dict) and "books" in raw_data:
        books_node = raw_data["books"]
        if isinstance(books_node, dict):
            for fname, entry in books_node.items():
                if isinstance(entry, dict):
                    _parse_item(fname, entry)
        elif isinstance(books_node, list):
            for entry in books_node:
                if not isinstance(entry, dict):
                    continue
                fname = entry.get("filename") or entry.get("epub_filename") or ""
                _parse_item(str(fname), entry)
    elif isinstance(raw_data, dict):
        for fname, entry in raw_data.items():
            if isinstance(entry, dict) and fname.lower().endswith(".epub"):
                _parse_item(fname, entry)
    elif isinstance(raw_data, list):
        for entry in raw_data:
            if not isinstance(entry, dict):
                continue
            fname = entry.get("filename") or entry.get("epub_filename") or ""
            _parse_item(str(fname), entry)

    logger.info("Loaded %d canonical book mapping(s) from %s", len(mapping), manifest_path)
    return mapping


def download_epubs_from_gdrive(
    folder_id: str,
    dest_dir: Path,
    service_account_json: str,
) -> List[Path]:
    """
    Recursively downloads all `.epub` files from a Google Drive folder (including Shared Drives
    and nested subfolders) into `dest_dir` via chunked `MediaIoBaseDownload`.
    """
    if not folder_id.strip():
        raise ValueError("Google Drive folder ID must not be empty.")
    if not service_account_json.strip():
        raise ValueError("GDRIVE_SERVICE_ACCOUNT_JSON environment variable is empty.")

    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseDownload
    except ImportError as exc:
        raise RuntimeError(
            "Google Drive download requires `google-api-python-client` and `google-auth`. "
            "Install dependencies with: pip install -r etl/requirements.txt"
        ) from exc

    raw_cred = service_account_json.strip()
    if raw_cred.startswith("{"):
        cred_info = json.loads(raw_cred)
        creds = service_account.Credentials.from_service_account_info(
            cred_info, scopes=_DRIVE_SCOPES
        )
    else:
        cred_path = Path(raw_cred)
        if not cred_path.is_file():
            raise FileNotFoundError(
                f"GDRIVE_SERVICE_ACCOUNT_JSON is neither valid JSON nor an existing file path: {cred_path}"
            )
        creds = service_account.Credentials.from_service_account_file(
            str(cred_path), scopes=_DRIVE_SCOPES
        )

    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    dest_dir.mkdir(parents=True, exist_ok=True)

    discovered: List[Tuple[str, str, int, str]] = []  # (file_id, file_name, size_bytes, rel_subdir)
    visited_folders = set()

    def _walk_folder(current_folder_id: str, rel_subdir: str = "") -> None:
        if current_folder_id in visited_folders:
            return
        visited_folders.add(current_folder_id)

        escaped_id = current_folder_id.replace("'", "\\'")
        query = f"'{escaped_id}' in parents and trashed = false"
        page_token: Optional[str] = None

        while True:
            resp = (
                service.files()
                .list(
                    q=query,
                    fields="nextPageToken, files(id, name, mimeType, size)",
                    pageSize=100,
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            for item in resp.get("files", []):
                fid = item["id"]
                name = str(item.get("name", "")).strip()
                mime = str(item.get("mimeType", "")).lower()
                if mime == _DRIVE_FOLDER_MIME:
                    safe_sub = re.sub(r"[\\/:*?\"<>|]+", "_", name).strip() or fid
                    next_sub = f"{rel_subdir}/{safe_sub}" if rel_subdir else safe_sub
                    _walk_folder(fid, next_sub)
                elif name.lower().endswith(".epub") or mime == "application/epub+zip":
                    if not name.lower().endswith(".epub"):
                        name = f"{name}.epub"
                    size_val = int(item.get("size") or 0)
                    discovered.append((fid, name, size_val, rel_subdir))

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

    logger.info("Scanning Google Drive folder '%s' recursively for .epub files...", folder_id)
    _walk_folder(folder_id.strip())
    discovered.sort(key=lambda x: (x[3], x[1], x[0]))
    logger.info("Found %d .epub file(s) in Google Drive folder '%s'", len(discovered), folder_id)

    downloaded_paths: List[Path] = []
    used_destinations = set()

    for fid, raw_name, expected_size, rel_subdir in discovered:
        safe_name = Path(raw_name).name  # strip any path traversal characters
        target_dir = dest_dir / rel_subdir if rel_subdir else dest_dir
        target_dir.mkdir(parents=True, exist_ok=True)
        dest_path = target_dir / safe_name

        # Prevent overwriting if two Drive files in the same folder share an identical name
        if dest_path in used_destinations:
            dest_path = target_dir / f"{dest_path.stem}_{fid[:8]}.epub"
        used_destinations.add(dest_path)

        if dest_path.exists() and expected_size > 0 and dest_path.stat().st_size == expected_size:
            logger.info("Using cached EPUB (size matches): %s", dest_path)
            downloaded_paths.append(dest_path)
            continue

        tmp_path = dest_path.with_suffix(".epub.part")
        logger.info("Downloading '%s' (%s bytes) -> %s", safe_name, expected_size or "?", dest_path)
        request = service.files().get_media(fileId=fid, supportsAllDrives=True)
        with open(tmp_path, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=8 * 1024 * 1024)
            done = False
            while not done:
                status, done = downloader.next_chunk()
                if status:
                    logger.debug("  %s: %d%%", safe_name, int(status.progress() * 100))
        tmp_path.replace(dest_path)
        downloaded_paths.append(dest_path)

    return downloaded_paths


def _discover_local_epubs(input_dir: Path) -> List[Path]:
    if not input_dir.exists():
        return []
    epubs = [p for p in input_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".epub"]
    epubs.sort(key=lambda p: (p.name.lower(), str(p)))
    return epubs


def _resolve_book_spec(
    epub_path: Path,
    manifest_map: Dict[str, BookSpec],
    used_slugs: Dict[str, BookSpec],
) -> BookSpec:
    # 1. Exact filename match in manifest
    if epub_path.name in manifest_map:
        return manifest_map[epub_path.name]

    # 2. Fallback to OPF metadata + cleaned filename
    title = _clean_filename_title(epub_path)
    author: Optional[str] = None
    edition: Optional[str] = None
    try:
        opf_meta = read_epub_metadata(epub_path)
        if opf_meta.title:
            title = opf_meta.title
        if opf_meta.author:
            author = opf_meta.author
        if opf_meta.edition:
            edition = opf_meta.edition
    except Exception as exc:
        logger.warning("Could not read OPF metadata from '%s': %s", epub_path.name, exc)

    base_slug = _sanitize_slug(epub_path.stem)
    slug = base_slug
    if slug in used_slugs and used_slugs[slug].title != title:
        suffix = hashlib.sha256(str(epub_path).encode("utf-8")).hexdigest()[:6]
        slug = f"{base_slug}_{suffix}"

    return BookSpec(
        slug=slug,
        title=title,
        author=author,
        edition=edition,
        initial_volume=_detect_filename_volume_hint(epub_path),
    )


def _init_database(db_path: Path) -> sqlite3.Connection:
    # Clean any previous database or stale sidecar journal files
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            candidate.unlink()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))

    # Android-safe pragmas MUST be applied before creating tables
    conn.execute("PRAGMA page_size = 4096;")
    conn.execute("PRAGMA journal_mode = DELETE;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    conn.execute("PRAGMA foreign_keys = ON;")

    conn.executescript(
        """
        CREATE TABLE db_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            author TEXT,
            edition TEXT,
            total_volumes INTEGER NOT NULL,
            total_entries INTEGER NOT NULL
        );

        CREATE TABLE book_volumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL REFERENCES books(id),
            volume_number INTEGER NOT NULL,
            min_page INTEGER,
            max_page INTEGER,
            total_entries INTEGER NOT NULL,
            UNIQUE(book_id, volume_number)
        );

        CREATE INDEX idx_book_volumes_book_id
            ON book_volumes(book_id, volume_number);

        CREATE VIRTUAL TABLE narrator_entries_fts USING fts5(
            header_norm,
            body_norm,
            book_id UNINDEXED,
            book_slug UNINDEXED,
            book_title UNINDEXED,
            edition UNINDEXED,
            volume UNINDEXED,
            page_number UNINDEXED,
            entry_number UNINDEXED,
            header_display UNINDEXED,
            body_display UNINDEXED,
            grading_tags_json UNINDEXED,
            tokenize='unicode61'
        );
        """
    )
    conn.commit()
    return conn


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(IO_CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _compress_gzip(src_path: Path, dst_path: Path) -> Tuple[str, int]:
    """Compresses `src_path` -> `dst_path` at gzip level 9 and returns `(sha256_gzip, size_bytes_gzip)`."""
    if dst_path.exists():
        dst_path.unlink()

    with open(src_path, "rb") as f_in:
        with gzip.open(dst_path, mode="wb", compresslevel=9) as f_out:
            while True:
                chunk = f_in.read(IO_CHUNK_SIZE)
                if not chunk:
                    break
                f_out.write(chunk)

    return _sha256_file(dst_path), dst_path.stat().st_size


def build_index(
    input_dir: Path,
    output_dir: Path,
    version: Optional[str] = None,
    manifest_path: Optional[Path] = None,
    gdrive_folder_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Executes the complete offline EPUB -> SQLite FTS5 -> gzip -> manifest.json pipeline.
    Returns the generated manifest dictionary.
    """
    sqlite_ver = verify_sqlite_fts5_support()
    logger.info("SQLite %s FTS5 verified OK.", sqlite_ver)

    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    resolved_version = (version or "").strip() or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if gdrive_folder_id and gdrive_folder_id.strip():
        sa_json = os.getenv("GDRIVE_SERVICE_ACCOUNT_JSON", "").strip()
        if not sa_json:
            raise RuntimeError(
                "--gdrive-folder-id was provided, but GDRIVE_SERVICE_ACCOUNT_JSON env var is not set."
            )
        download_epubs_from_gdrive(
            folder_id=gdrive_folder_id.strip(),
            dest_dir=input_dir,
            service_account_json=sa_json,
        )

    epub_files = _discover_local_epubs(input_dir)
    if not epub_files:
        raise FileNotFoundError(
            f"No .epub files found in '{input_dir}'. Provide local EPUBs or pass --gdrive-folder-id."
        )

    manifest_map = load_books_manifest(manifest_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    db_path = output_dir / DB_FILENAME
    gz_path = output_dir / GZIP_FILENAME
    manifest_out_path = output_dir / MANIFEST_FILENAME

    conn = _init_database(db_path)

    # Track books by slug so multi-file volumes mapped to the same canonical slug merge cleanly
    book_id_by_slug: Dict[str, int] = {}
    book_spec_by_slug: Dict[str, BookSpec] = {}
    vol_stats_by_book_id: Dict[int, Dict[int, VolumeStats]] = {}
    total_entries_by_book_id: Dict[int, int] = {}
    grand_total_entries = 0

    insert_fts_sql = """
        INSERT INTO narrator_entries_fts (
            header_norm,
            body_norm,
            book_id,
            book_slug,
            book_title,
            edition,
            volume,
            page_number,
            entry_number,
            header_display,
            body_display,
            grading_tags_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """

    try:
        for epub_idx, epub_path in enumerate(epub_files, start=1):
            spec = _resolve_book_spec(epub_path, manifest_map, book_spec_by_slug)
            logger.info(
                "[%d/%d] Indexing '%s' -> slug='%s', title='%s'",
                epub_idx,
                len(epub_files),
                epub_path.name,
                spec.slug,
                spec.title,
            )

            if spec.slug not in book_id_by_slug:
                cur = conn.execute(
                    """
                    INSERT INTO books (slug, title, author, edition, total_volumes, total_entries)
                    VALUES (?, ?, ?, ?, 0, 0);
                    """,
                    (spec.slug, spec.title, spec.author, spec.edition),
                )
                book_id = int(cur.lastrowid)
                book_id_by_slug[spec.slug] = book_id
                book_spec_by_slug[spec.slug] = spec
                vol_stats_by_book_id[book_id] = {}
                total_entries_by_book_id[book_id] = 0
                conn.commit()
            else:
                book_id = book_id_by_slug[spec.slug]

            canonical_spec = book_spec_by_slug[spec.slug]
            book_vols = vol_stats_by_book_id[book_id]

            batch: List[Tuple[Any, ...]] = []
            file_entries = 0

            for entry in stream_epub_entries(epub_path, initial_volume=spec.initial_volume):
                vol_num = entry.volume
                page_num = entry.page_number
                if vol_num not in book_vols:
                    book_vols[vol_num] = VolumeStats()
                book_vols[vol_num].record(page_num)

                batch.append(
                    (
                        entry.header_norm,
                        entry.body_norm,
                        book_id,
                        canonical_spec.slug,
                        canonical_spec.title,
                        canonical_spec.edition or "",
                        vol_num,
                        page_num,
                        entry.entry_number or "",
                        entry.header_display,
                        entry.body_display,
                        entry.grading_tags_json,
                    )
                )
                file_entries += 1

                if len(batch) >= BATCH_SIZE:
                    conn.executemany(insert_fts_sql, batch)
                    conn.commit()
                    batch.clear()

            if batch:
                conn.executemany(insert_fts_sql, batch)
                conn.commit()
                batch.clear()

            total_entries_by_book_id[book_id] += file_entries
            grand_total_entries += file_entries
            logger.info(
                "  -> Indexed %d entries across %d volume(s) from '%s'",
                file_entries,
                len(book_vols),
                epub_path.name,
            )

        # Populate `book_volumes` and update final `books` totals
        books_summary: List[Dict[str, Any]] = []
        for slug, book_id in sorted(book_id_by_slug.items(), key=lambda kv: kv[1]):
            spec = book_spec_by_slug[slug]
            vol_map = vol_stats_by_book_id[book_id]
            total_vols = len(vol_map)
            total_ent = total_entries_by_book_id[book_id]

            for vol_num in sorted(vol_map.keys()):
                st = vol_map[vol_num]
                conn.execute(
                    """
                    INSERT INTO book_volumes (book_id, volume_number, min_page, max_page, total_entries)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (book_id, vol_num, st.min_page, st.max_page, st.total_entries),
                )

            conn.execute(
                """
                UPDATE books
                SET total_volumes = ?, total_entries = ?
                WHERE id = ?;
                """,
                (total_vols, total_ent, book_id),
            )
            books_summary.append(
                {
                    "id": book_id,
                    "slug": spec.slug,
                    "title": spec.title,
                    "author": spec.author,
                    "edition": spec.edition,
                    "total_volumes": total_vols,
                    "total_entries": total_ent,
                }
            )

        # Populate db_meta
        meta_rows = [
            ("version", resolved_version),
            ("schema_version", str(SCHEMA_VERSION)),
            ("built_at", built_at),
            ("total_books", str(len(books_summary))),
            ("total_entries", str(grand_total_entries)),
            ("fts_tokenizer", "unicode61"),
        ]
        conn.executemany(
            "INSERT OR REPLACE INTO db_meta (key, value) VALUES (?, ?);",
            meta_rows,
        )
        conn.commit()

        # Finalize cleanly in exact required order for Android OPEN_READONLY compatibility:
        # 1. Optimize FTS5 inverted index
        logger.info("Optimizing FTS5 inverted index...")
        conn.execute("INSERT INTO narrator_entries_fts(narrator_entries_fts) VALUES('optimize');")
        conn.commit()

        # 2. VACUUM to compact pages and rewrite cleanly at 4096-byte page size
        logger.info("Running VACUUM...")
        prev_isolation = conn.isolation_level
        conn.isolation_level = None
        try:
            conn.execute("VACUUM;")

            # 3. Force DELETE journal mode (NEVER leave DB in WAL mode)
            jm_row = conn.execute("PRAGMA journal_mode = DELETE;").fetchone()
            journal_mode = str(jm_row[0]).lower() if jm_row else ""
            if journal_mode != "delete":
                raise RuntimeError(f"Expected PRAGMA journal_mode=delete, got '{journal_mode}'")

            # 4. Verify integrity_check == ok
            ic_row = conn.execute("PRAGMA integrity_check;").fetchone()
            integrity = str(ic_row[0]).lower() if ic_row else ""
            if integrity != "ok":
                raise RuntimeError(f"SQLite integrity_check failed: {ic_row}")
            logger.info("SQLite finalized cleanly (journal_mode=%s, integrity_check=%s).", journal_mode, integrity)
        finally:
            conn.isolation_level = prev_isolation
    finally:
        conn.close()

    # Verify no stray WAL/SHM/journal sidecar files exist
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    # Package & generate manifest.json
    sha256_db = _sha256_file(db_path)
    size_bytes_db = db_path.stat().st_size

    logger.info("Compressing %s (%d bytes) -> %s (gzip level 9)...", db_path.name, size_bytes_db, gz_path.name)
    sha256_gzip, size_bytes_gzip = _compress_gzip(db_path, gz_path)

    manifest_payload: Dict[str, Any] = {
        "version": resolved_version,
        "schema_version": SCHEMA_VERSION,
        "built_at": built_at,
        "db_filename": DB_FILENAME,
        "gzip_filename": GZIP_FILENAME,
        "sha256_db": sha256_db,
        "sha256_gzip": sha256_gzip,
        "size_bytes_db": size_bytes_db,
        "size_bytes_gzip": size_bytes_gzip,
        "total_entries": grand_total_entries,
        "books": books_summary,
    }
    manifest_out_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    ratio = (1.0 - (size_bytes_gzip / size_bytes_db)) * 100.0 if size_bytes_db > 0 else 0.0
    logger.info(
        "Build complete! Version=%s | Books=%d | Entries=%d | DB=%d B | GZ=%d B (%.1f%% saved)",
        resolved_version,
        len(books_summary),
        grand_total_entries,
        size_bytes_db,
        size_bytes_gzip,
        ratio,
    )
    return manifest_payload


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build standalone offline Android-safe SQLite FTS5 index from classical Arabic Rijal EPUBs."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("etl/input_epubs"),
        help="Local directory containing .epub files (default: etl/input_epubs).",
    )
    parser.add_argument(
        "--gdrive-folder-id",
        type=str,
        default=None,
        help="Optional Google Drive folder ID to recursively download .epub files into --input-dir.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Optional path to books_manifest.json mapping exact filenames to canonical book metadata.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dist"),
        help="Output directory for rawih_index.sqlite, rawih_index.sqlite.gz, and manifest.json (default: dist/).",
    )
    parser.add_argument(
        "--version",
        type=str,
        default=None,
        help="Index version string or GitHub release tag (default: UTC timestamp).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        build_index(
            input_dir=args.input_dir,
            output_dir=args.output_dir,
            version=args.version,
            manifest_path=args.manifest,
            gdrive_folder_id=args.gdrive_folder_id,
        )
        return 0
    except Exception as exc:
        logger.error("FTS5 index build failed: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
