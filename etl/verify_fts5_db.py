#!/usr/bin/env python3
"""
Standalone Verification & Self-Test Suite for the RawihGrading Offline SQLite FTS5 Index.

Modes:
  Mode A (--self-test):
    Generates a synthetic 2-volume Arabic Rijal EPUB in /tmp/, executes the full
    `etl.build_fts5_db` pipeline, and validates multi-volume detection, Arabic ordinals,
    page-reset fallback, normalization, verbatim Jarh wa Ta'dil grading extraction,
    exact-phrase FTS5 MATCH + bm25() queries, read-only open, DELETE journal mode,
    integrity_check == ok, and gzip/SHA-256 manifest integrity.

  Mode B (--db dist/rawih_index.sqlite --manifest dist/manifest.json):
    Audits a real built database and manifest, verifying schema, integrity_check,
    journal_mode == delete, non-zero books/volumes/entries, SHA-256 checksums,
    read-only SQLite access, and sample Arabic FTS5 MATCH queries with bm25().

Exits with status 0 on success and non-zero on any failure.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from etl.arabic_utils import extract_grading_tags, normalize_arabic, to_western_digits
from etl.build_fts5_db import SCHEMA_VERSION, build_index
from etl.epub_parser import parse_arabic_ordinal, stream_epub_entries

IO_CHUNK_SIZE = 1024 * 1024

REQUIRED_TABLES = {
    "db_meta",
    "books",
    "book_volumes",
    "narrator_entries_fts",
}

REQUIRED_FTS_COLUMNS = {
    "header_norm",
    "body_norm",
    "book_id",
    "book_slug",
    "book_title",
    "edition",
    "volume",
    "page_number",
    "entry_number",
    "header_display",
    "body_display",
    "grading_tags_json",
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(IO_CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _open_readonly_uri(db_path: Path) -> sqlite3.Connection:
    """Opens SQLite in strict read-only immutable URI mode matching Android OPEN_READONLY."""
    encoded = urllib.parse.quote(str(db_path.resolve()), safe="/:")
    uri = f"file:{encoded}?mode=ro&immutable=1"
    return sqlite3.connect(uri, uri=True)


def _create_synthetic_two_volume_epub(epub_path: Path) -> None:
    """Creates a valid, realistic 2-volume Arabic Turath/Shamela-style EPUB in `epub_path`."""
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""

    content_opf = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="BookId">urn:uuid:rawih-selftest-0001</dc:identifier>
    <dc:title>كتاب التراجم التجريبي في الجرح والتعديل</dc:title>
    <dc:creator>الإمام الحافظ التجريبي</dc:creator>
    <dc:publisher>دار التراث المحقق</dc:publisher>
    <dc:language>ar</dc:language>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="ch1" href="ch01_vol1.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch2" href="ch02_vol2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="ch1"/>
    <itemref idref="ch2"/>
  </spine>
</package>
"""

    nav_xhtml = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="ar" dir="rtl">
  <head><title>فهرس الكتاب</title></head>
  <body>
    <nav epub:type="toc">
      <ol>
        <li><a href="ch01_vol1.xhtml">الجزء الأول</a></li>
        <li><a href="ch02_vol2.xhtml">الجزء الثاني</a></li>
      </ol>
    </nav>
  </body>
</html>
"""

    ch1_xhtml = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="ar" dir="rtl">
  <head><title>الجزء الأول</title></head>
  <body>
    <h1>الجزء الأول</h1>
    <p>(١/٢٤٥)</p>
    <h2>101 - مَالِكُ بْنُ أَنَسٍ الأَصْبَحِيُّ</h2>
    <p>إِمَامٌ ثِقَةٌ ثَبْتٌ حَافِظٌ، قَالَ أَحْمَدُ بْنُ حَنْبَلٍ: هُوَ أَثْبَتُ النَّاسِ فِي الزُّهْرِيِّ، رَوَاهُ البُخَارِيُّ وَمُسْلِمٌ.</p>
    <span epub:type="pagebreak" title="1/246"/>
    <p class="title">١٠٢ - سُفْيَانُ بْنُ سَعِيدٍ الثَّوْرِيُّ</p>
    <p>ثِقَةٌ حَافِظٌ، وَقَدْ قِيلَ إِنَّهُ مُدَلِّسٌ، وَلَا بَأْسَ بِهِ عِنْدَ أَهْلِ العِلْمِ.</p>
  </body>
</html>
"""

    ch2_xhtml = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="ar" dir="rtl">
  <head><title>الجزء الثاني</title></head>
  <body>
    <h1>الجزء الثاني</h1>
    <p>ج ٢ ص ١٥</p>
    <h2>201 - فُلَانُ بْنُ فُلَانٍ الكُوفِيُّ</h2>
    <p>قَالَ يَحْيَى بْنُ مَعِينٍ: لَيْسَ بِثِقَةٍ، وَقَالَ البُخَارِيُّ: مُنْكَرُ الحَدِيثِ، وَفِيهِ نَظَرٌ، لَيْسَ بِشَيْءٍ.</p>
    <span epub:type="pagebreak" title="16"/>
    <h2>202 - عَبْدُ الرَّحْمَنِ بْنُ صَخْرٍ أَبُو هُرَيْرَةَ</h2>
    <p>صَحَابِيٌّ جَلِيلٌ حَافِظٌ، صَالِحُ الحَدِيثِ، حَسَنُ الحَدِيثِ، لَيْسَ بِضَعِيفٍ.</p>
  </body>
</html>
"""

    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/ch01_vol1.xhtml", ch1_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/ch02_vol2.xhtml", ch2_xhtml, compress_type=zipfile.ZIP_DEFLATED)


def _create_page_reset_test_epub(epub_path: Path) -> None:
    """Creates a minimal EPUB without volume headers to verify Priority 3 page-reset fallback."""
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""
    content_opf = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>اختبار إعادة ترقيم الصفحات</dc:title>
  </metadata>
  <manifest>
    <item id="p1" href="part1.xhtml" media-type="application/xhtml+xml"/>
    <item id="p2" href="part2.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="p1"/>
    <itemref idref="p2"/>
  </spine>
</package>
"""
    part1 = """<html xmlns="http://www.w3.org/1999/xhtml"><body dir="rtl">
      <p>[ص: 15]</p>
      <h2>1 - الراوي الأول</h2>
      <p>صدوق حسن الحديث.</p>
    </body></html>"""
    part2 = """<html xmlns="http://www.w3.org/1999/xhtml"><body dir="rtl">
      <p>[ص: 1]</p>
      <h2>2 - الراوي الثاني</h2>
      <p>مقبول مستور.</p>
    </body></html>"""
    with zipfile.ZipFile(epub_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("content.opf", content_opf)
        zf.writestr("part1.xhtml", part1)
        zf.writestr("part2.xhtml", part2)


def _verify_arabic_utilities() -> None:
    # 1. Digit conversion
    assert to_western_digits("٠١٢٣٤٥٦٧٨٩ و ۰۱۲۳۴۵۶۷۸۹") == "0123456789 و 0123456789"

    # 2. Arabic normalization
    norm = normalize_arabic("إِبْرَاهِيمُ بْنُ أَحْمَدَ، أَبُو إِسْحَاقَ — مُوسَىٰ وَمُؤْمِنٌ وَبِئْرٌ وَثِقَةٌ!")
    assert norm == "ابراهيم بن احمد ابو اسحاق موسي ومومن وبير وثقه", f"Unexpected normalization: {norm!r}"

    # 3. Arabic ordinals (1..40 spot-checks)
    ordinal_cases = {
        "الأول": 1,
        "الأولى": 1,
        "الثاني": 2,
        "العاشر": 10,
        "الحادي عشر": 11,
        "التاسع عشر": 19,
        "العشرون": 20,
        "الحادي والعشرون": 21,
        "الخامس والعشرين": 25,
        "الثلاثون": 30,
        "الثامن والثلاثون": 38,
        "الأربعون": 40,
        "الأربعين": 40,
        "١٤": 14,
    }
    for raw, expected in ordinal_cases.items():
        got = parse_arabic_ordinal(raw)
        assert got == expected, f"parse_arabic_ordinal({raw!r}) = {got}, expected {expected}"

    # 4. Grading tag extraction (negation awareness, no false positives, deduplication, position sorting)
    sample = "هُوَ ثِقَةٌ ثَبْتٌ، رَوَاهُ البُخَارِيُّ، وَقَالَ غَيْرُهُ: لَيْسَ بِثِقَةٍ، فِيهِ نَظَرٌ، لَيْسَ بِضَعِيفٍ، ثِقَةٌ."
    tags = extract_grading_tags(sample)
    by_canon = {t["canonical_term"]: t for t in tags}

    assert "ثقة ثبت" in by_canon and by_canon["ثقة ثبت"]["category"] == "ta_dil"
    assert "ليس بثقة" in by_canon and by_canon["ليس بثقة"]["category"] == "jarh"
    assert "فيه نظر" in by_canon and by_canon["فيه نظر"]["category"] == "caution"
    assert "ليس بضعيف" in by_canon and by_canon["ليس بضعيف"]["category"] == "ta_dil"
    # Negation safety: `ضعيف` inside `ليس بضعيف` must NOT be emitted
    assert "ضعيف" not in by_canon, f"Negated phrase leaked sub-term 'ضعيف': {tags}"
    # Boundary safety: `واه` inside `رواه` must NOT be emitted
    assert "واه" not in by_canon, f"False positive 'واه' matched inside 'رواه': {tags}"
    # Exact verbatim slices & ascending order
    positions = [int(t["start_index"]) for t in tags]
    assert positions == sorted(positions), f"Tags not sorted by position: {tags}"
    for t in tags:
        s, e = int(t["start_index"]), int(t["end_index"])
        assert sample[s:e] == t["keyword_verbatim"], f"Verbatim slice mismatch: {t}"


def audit_database(db_path: Path, manifest_path: Path) -> Dict[str, Any]:
    """
    Audits a built SQLite FTS5 database and its manifest.json.
    Raises AssertionError / RuntimeError on any integrity or schema violation.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest file not found: {manifest_path}")

    # Check no WAL/SHM sidecar files exist next to the DB
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{db_path}{suffix}")
        if sidecar.exists():
            raise AssertionError(f"Forbidden SQLite sidecar file exists (Android OPEN_READONLY hazard): {sidecar}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    required_manifest_keys = {
        "version",
        "schema_version",
        "built_at",
        "db_filename",
        "gzip_filename",
        "sha256_db",
        "sha256_gzip",
        "size_bytes_db",
        "size_bytes_gzip",
        "total_entries",
        "books",
    }
    missing_keys = required_manifest_keys - set(manifest.keys())
    if missing_keys:
        raise AssertionError(f"manifest.json missing required keys: {sorted(missing_keys)}")
    if int(manifest["schema_version"]) != SCHEMA_VERSION:
        raise AssertionError(f"Unexpected schema_version: {manifest['schema_version']} (expected {SCHEMA_VERSION})")

    # Verify DB checksum & size
    actual_db_size = db_path.stat().st_size
    actual_db_sha = _sha256_file(db_path)
    if actual_db_size != int(manifest["size_bytes_db"]):
        raise AssertionError(
            f"DB size mismatch: actual={actual_db_size} vs manifest={manifest['size_bytes_db']}"
        )
    if actual_db_sha != manifest["sha256_db"]:
        raise AssertionError(
            f"DB SHA-256 mismatch: actual={actual_db_sha} vs manifest={manifest['sha256_db']}"
        )

    # Verify GZIP checksum & size if present alongside DB
    gz_path = db_path.parent / str(manifest["gzip_filename"])
    if not gz_path.is_file():
        raise FileNotFoundError(f"Expected gzip archive not found: {gz_path}")
    actual_gz_size = gz_path.stat().st_size
    actual_gz_sha = _sha256_file(gz_path)
    if actual_gz_size != int(manifest["size_bytes_gzip"]):
        raise AssertionError(
            f"GZIP size mismatch: actual={actual_gz_size} vs manifest={manifest['size_bytes_gzip']}"
        )
    if actual_gz_sha != manifest["sha256_gzip"]:
        raise AssertionError(
            f"GZIP SHA-256 mismatch: actual={actual_gz_sha} vs manifest={manifest['sha256_gzip']}"
        )

    # Verify SQLite PRAGMAs (open standard ro first to check journal_mode cleanly)
    conn_check = sqlite3.connect(f"file:{urllib.parse.quote(str(db_path.resolve()), safe='/:')}?mode=ro", uri=True)
    try:
        jm_row = conn_check.execute("PRAGMA journal_mode;").fetchone()
        journal_mode = str(jm_row[0]).lower() if jm_row else ""
        if journal_mode != "delete":
            raise AssertionError(f"PRAGMA journal_mode must be 'delete', got '{journal_mode}'")

        ps_row = conn_check.execute("PRAGMA page_size;").fetchone()
        page_size = int(ps_row[0]) if ps_row else 0
        if page_size != 4096:
            raise AssertionError(f"PRAGMA page_size must be 4096, got {page_size}")

        ic_row = conn_check.execute("PRAGMA integrity_check;").fetchone()
        integrity = str(ic_row[0]).lower() if ic_row else ""
        if integrity != "ok":
            raise AssertionError(f"PRAGMA integrity_check failed: {ic_row}")
    finally:
        conn_check.close()

    # Open in strict immutable read-only mode (simulates Android androidx.sqlite OPEN_READONLY)
    conn = _open_readonly_uri(db_path)
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }
        missing_tables = REQUIRED_TABLES - tables
        if missing_tables:
            raise AssertionError(f"Missing required SQLite tables: {sorted(missing_tables)}")

        fts_cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(narrator_entries_fts);").fetchall()
        }
        missing_cols = REQUIRED_FTS_COLUMNS - fts_cols
        if missing_cols:
            raise AssertionError(f"narrator_entries_fts missing columns: {sorted(missing_cols)}")

        books_rows = conn.execute(
            "SELECT id, slug, title, author, edition, total_volumes, total_entries FROM books ORDER BY id;"
        ).fetchall()
        volumes_count = int(conn.execute("SELECT COUNT(*) FROM book_volumes;").fetchone()[0])
        entries_count = int(conn.execute("SELECT COUNT(*) FROM narrator_entries_fts;").fetchone()[0])

        if not books_rows:
            raise AssertionError("Database has 0 books.")
        if volumes_count <= 0:
            raise AssertionError("Database has 0 book_volumes rows.")
        if entries_count <= 0:
            raise AssertionError("Database has 0 narrator_entries_fts entries.")
        if entries_count != int(manifest["total_entries"]):
            raise AssertionError(
                f"Entry count mismatch: DB={entries_count} vs manifest={manifest['total_entries']}"
            )
        if len(books_rows) != len(manifest["books"]):
            raise AssertionError(
                f"Books count mismatch: DB={len(books_rows)} vs manifest={len(manifest['books'])}"
            )

        # Sample Arabic FTS5 MATCH + bm25() queries
        sample_queries: List[str] = ["محمد", "ثقه", "ضعيف"]
        # Dynamically add the first meaningful normalized token from the DB itself so audit passes on any corpus
        first_row = conn.execute(
            "SELECT header_norm FROM narrator_entries_fts WHERE length(header_norm) > 2 LIMIT 1;"
        ).fetchone()
        dynamic_token: Optional[str] = None
        if first_row and first_row[0]:
            for tok in str(first_row[0]).split():
                if len(tok) >= 3 and not tok.isdigit():
                    dynamic_token = tok
                    break
        if dynamic_token and dynamic_token not in sample_queries:
            sample_queries.insert(0, dynamic_token)

        query_stats: List[Tuple[str, int, float]] = []
        any_hit = False
        for q in sample_queries:
            q_norm = normalize_arabic(q)
            if not q_norm:
                continue
            fts_expr = f'"{q_norm}"'
            t0 = time.perf_counter()
            hits = conn.execute(
                """
                SELECT book_title, volume, page_number, header_display, bm25(narrator_entries_fts) AS rank
                FROM narrator_entries_fts
                WHERE narrator_entries_fts MATCH ?
                ORDER BY rank
                LIMIT 5;
                """,
                (fts_expr,),
            ).fetchall()
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            query_stats.append((q_norm, len(hits), elapsed_ms))
            if hits:
                any_hit = True

        if not any_hit:
            raise AssertionError(
                f"None of the sample Arabic FTS5 MATCH queries returned results: {sample_queries}"
            )

        return {
            "version": manifest["version"],
            "journal_mode": "delete",
            "integrity": "ok",
            "books": books_rows,
            "volumes_count": volumes_count,
            "entries_count": entries_count,
            "size_bytes_db": actual_db_size,
            "size_bytes_gzip": actual_gz_size,
            "query_stats": query_stats,
        }
    finally:
        conn.close()


def _print_summary_table(report: Dict[str, Any]) -> None:
    db_mb = report["size_bytes_db"] / (1024 * 1024)
    gz_mb = report["size_bytes_gzip"] / (1024 * 1024)
    ratio = (
        (1.0 - (report["size_bytes_gzip"] / report["size_bytes_db"])) * 100.0
        if report["size_bytes_db"] > 0
        else 0.0
    )

    print("\n" + "=" * 78)
    print("RAWIHGRADING OFFLINE SQLITE FTS5 AUDIT SUMMARY")
    print("=" * 78)
    print(f"  Version         : {report['version']}")
    print(f"  Journal Mode    : {report['journal_mode']} (Android OPEN_READONLY safe)")
    print(f"  Integrity Check : {report['integrity']}")
    print(f"  Books / Volumes : {len(report['books'])} book(s) / {report['volumes_count']} volume(s)")
    print(f"  Total Entries   : {report['entries_count']:,}")
    print(f"  DB Size         : {report['size_bytes_db']:,} B ({db_mb:.2f} MiB)")
    print(f"  GZIP Size (L9)  : {report['size_bytes_gzip']:,} B ({gz_mb:.2f} MiB, -{ratio:.1f}%)")
    print("-" * 78)
    print(f"  {'ID':<4} {'SLUG':<26} {'VOLS':>5} {'ENTRIES':>9}  TITLE")
    print("-" * 78)
    for row in report["books"]:
        bid, slug, title, _author, _edition, t_vols, t_ent = row
        print(f"  {bid:<4} {slug[:26]:<26} {t_vols:>5} {t_ent:>9,}  {title}")
    print("-" * 78)
    print("  Sample FTS5 MATCH + bm25() Queries:")
    for q_norm, hit_count, ms in report["query_stats"]:
        print(f"    MATCH \"{q_norm}\" -> {hit_count} hit(s) in {ms:.2f} ms")
    print("=" * 78 + "\n")


def run_self_test() -> int:
    print("Running RawihGrading offline SQLite FTS5 self-test...")

    # 1. Verify Arabic utils & grading extractor directly
    _verify_arabic_utilities()
    print("[PASS] Arabic digit conversion, normalization, ordinals (1..40), and grading extraction")

    with tempfile.TemporaryDirectory(dir="/tmp", prefix="rawih_fts5_selftest_") as tmp_str:
        tmp_dir = Path(tmp_str)
        input_dir = tmp_dir / "epubs"
        output_dir = tmp_dir / "dist"
        input_dir.mkdir(parents=True, exist_ok=True)

        # 2. Test Priority 3 page-reset fallback directly on synthetic EPUB
        reset_epub = tmp_dir / "page_reset_test.epub"
        _create_page_reset_test_epub(reset_epub)
        reset_entries = list(stream_epub_entries(reset_epub))
        assert len(reset_entries) == 2, f"Expected 2 entries in page-reset test, got {len(reset_entries)}"
        assert reset_entries[0].volume == 1 and reset_entries[0].page_number == 15
        assert reset_entries[1].volume == 2 and reset_entries[1].page_number == 1
        print("[PASS] Priority 3 page-reset fallback (last_page > 10 -> page 1 increments volume)")

        # 3. Generate synthetic 2-volume Arabic EPUB and manifest, then run full build_index pipeline
        epub_path = input_dir / "synthetic_rijal_2vol.epub"
        _create_synthetic_two_volume_epub(epub_path)

        manifest_input = tmp_dir / "books_manifest.json"
        manifest_input.write_text(
            json.dumps(
                {
                    "books": {
                        "synthetic_rijal_2vol.epub": {
                            "slug": "synthetic_rijal",
                            "title": "كتاب التراجم التجريبي في الجرح والتعديل",
                            "author": "الإمام الحافظ التجريبي",
                            "edition": "طبعة الاختبار المحققة",
                        }
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        manifest_out = build_index(
            input_dir=input_dir,
            output_dir=output_dir,
            version="selftest-v1",
            manifest_path=manifest_input,
        )

        db_path = output_dir / "rawih_index.sqlite"
        gz_path = output_dir / "rawih_index.sqlite.gz"
        manifest_out_path = output_dir / "manifest.json"

        # 4. Run full database & manifest audit
        report = audit_database(db_path, manifest_out_path)
        assert len(report["books"]) == 1
        assert report["volumes_count"] == 2, f"Expected 2 volumes, got {report['volumes_count']}"
        assert report["entries_count"] == 4, f"Expected 4 entries, got {report['entries_count']}"

        # 5. Verify gunzip round-trip reproduces byte-for-byte identical SQLite DB
        with gzip.open(gz_path, "rb") as gz_in:
            gunzipped_sha = hashlib.sha256(gz_in.read()).hexdigest()
        assert gunzipped_sha == manifest_out["sha256_db"], "Gzipped DB did not decompress to identical SHA-256"
        print("[PASS] GZIP level-9 round-trip & SHA-256 verification")

        # 6. Verify exact-phrase FTS5 MATCH + bm25(), volumes, pages, entry numbers, & grading tags
        conn = _open_readonly_uri(db_path)
        try:
            vol_rows = conn.execute(
                "SELECT volume_number, min_page, max_page, total_entries FROM book_volumes ORDER BY volume_number;"
            ).fetchall()
            assert vol_rows == [(1, 245, 246, 2), (2, 15, 16, 2)], f"Unexpected book_volumes: {vol_rows}"
            print("[PASS] Multi-volume & printed page detection (Vol 1: pp. 245-246, Vol 2: pp. 15-16)")

            # Exact phrase FTS5 MATCH on normalized Arabic for vocalized narrator Malik ibn Anas
            malik_query = f'"{normalize_arabic("مالك بن أنس")}"'
            malik_rows = conn.execute(
                """
                SELECT volume, page_number, entry_number, header_display, body_display,
                       grading_tags_json, bm25(narrator_entries_fts) AS score
                FROM narrator_entries_fts
                WHERE narrator_entries_fts MATCH ?
                ORDER BY score;
                """,
                (malik_query,),
            ).fetchall()
            assert len(malik_rows) == 1, f"Expected 1 hit for Malik ibn Anas, got {len(malik_rows)}"
            m_vol, m_pg, m_entry, m_head, m_body, m_tags_json, _m_score = malik_rows[0]
            assert (m_vol, m_pg, m_entry) == (1, 245, "101")
            assert "مَالِكُ" in m_head, "Tashkeel was not preserved verbatim in header_display"
            m_tags = json.loads(m_tags_json)
            m_canons = {t["canonical_term"]: t["category"] for t in m_tags}
            assert m_canons.get("ثقة ثبت") == "ta_dil"
            assert m_canons.get("إمام") == "ta_dil"
            assert m_canons.get("حافظ") == "ta_dil"
            assert "واه" not in m_canons, "False positive 'واه' in 'رواه البخاري'"

            # Exact phrase FTS5 MATCH on Volume 2 criticized narrator
            jarh_query = f'"{normalize_arabic("منكر الحديث")}"'
            jarh_rows = conn.execute(
                """
                SELECT volume, page_number, entry_number, grading_tags_json, bm25(narrator_entries_fts) AS score
                FROM narrator_entries_fts
                WHERE narrator_entries_fts MATCH ?
                ORDER BY score;
                """,
                (jarh_query,),
            ).fetchall()
            assert len(jarh_rows) == 1
            j_vol, j_pg, j_entry, j_tags_json, _ = jarh_rows[0]
            assert (j_vol, j_pg, j_entry) == (2, 15, "201")
            j_canons = {t["canonical_term"]: t["category"] for t in json.loads(j_tags_json)}
            assert j_canons.get("ليس بثقة") == "jarh"
            assert "ثقة" not in j_canons, "Negated 'ليس بثقة' leaked positive 'ثقة'"
            assert j_canons.get("منكر الحديث") == "jarh"
            assert j_canons.get("فيه نظر") == "caution"
            assert j_canons.get("ليس بشيء") == "jarh"

            # Exact phrase FTS5 MATCH on Abu Hurayrah (Vol 2 p. 16, negated jarh -> ta_dil)
            abu_query = f'"{normalize_arabic("أبو هريرة")}"'
            abu_rows = conn.execute(
                """
                SELECT volume, page_number, entry_number, grading_tags_json
                FROM narrator_entries_fts
                WHERE narrator_entries_fts MATCH ?
                ORDER BY bm25(narrator_entries_fts);
                """,
                (abu_query,),
            ).fetchall()
            assert len(abu_rows) == 1
            a_vol, a_pg, a_entry, a_tags_json = abu_rows[0]
            assert (a_vol, a_pg, a_entry) == (2, 16, "202")
            a_canons = {t["canonical_term"]: t["category"] for t in json.loads(a_tags_json)}
            assert a_canons.get("ليس بضعيف") == "ta_dil"
            assert "ضعيف" not in a_canons
            assert a_canons.get("صالح الحديث") == "ta_dil"
            assert a_canons.get("حسن الحديث") == "ta_dil"
            print("[PASS] Exact-phrase FTS5 MATCH + bm25() & verbatim Jarh/Caution/Ta'dil tags")
        finally:
            conn.close()

        _print_summary_table(report)

    print("ALL SELF-TESTS PASSED 100%.")
    return 0


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify or self-test the RawihGrading offline SQLite FTS5 index."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run end-to-end synthetic 2-volume Arabic EPUB self-test in /tmp/.",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Path to built SQLite FTS5 database (e.g., dist/rawih_index.sqlite).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Path to generated manifest.json (e.g., dist/manifest.json).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    try:
        if args.self_test:
            return run_self_test()

        if args.db is None or args.manifest is None:
            print(
                "ERROR: Specify either --self-test OR both --db <path> and --manifest <path>.",
                file=sys.stderr,
            )
            return 2

        report = audit_database(args.db, args.manifest)
        _print_summary_table(report)
        print("DATABASE AUDIT PASSED 100%.")
        return 0
    except Exception as exc:
        print(f"VERIFICATION FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
