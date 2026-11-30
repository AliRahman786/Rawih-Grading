"""
Comprehensive unit & integration tests for:
1. Deterministic Turath.io / Shamela multi-volume & page marker detection (zero LLM calls).
2. Low-memory chapter-by-chapter EPUB streaming parser & OPF/TOC spine reader.
3. Non-blocking 1 MB chunked upload streaming to `/tmp/` with magic-byte validation & cleanup.
4. Synchronous background worker (`process_admin_upload_job`) with fresh DB session,
   auto-upserted `book_volumes` (NULL PDF columns when PDF omitted), batched inserts,
   error rollback, and `/tmp/` cleanup in `finally`.
5. Admin Portal HTML/JS checks (`Combined Multi-Volume EPUB`, optional PDF, 3s polling, legacy compatibility).
"""
import asyncio
import hashlib
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import List, Optional

from backend.api.v1.endpoints.admin_upload import stream_upload_to_tmp
from backend.api.v1.endpoints.admin_web import _ADMIN_PORTAL_HTML
from backend.workers.streaming_epub_worker import (
    _find_opf_path,
    _parse_opf_spine_and_toc,
    build_progress_payload,
    detect_arabic_ordinal_volume,
    detect_volume_and_page_marker,
    parse_chapter_streaming,
    parse_progress_payload,
    process_admin_upload_job,
    serialize_job_status,
)

try:
    import sqlalchemy
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    _HAS_SQLALCHEMY = True
except ImportError:
    _HAS_SQLALCHEMY = False

try:
    from fastapi.testclient import TestClient  # noqa: F401
    _HAS_TESTCLIENT = True
except Exception:
    _HAS_TESTCLIENT = False


def _build_synthetic_multi_volume_epub(target_path: str) -> None:
    """Creates a realistic 4-volume Turath.io / Shamela combined EPUB archive on disk."""
    container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""
    opf_xml = """<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="BookId">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>ميزان الاعتدال في نقد الرجال</dc:title>
    <dc:creator>شمس الدين الذهبي</dc:creator>
    <dc:language>ar</dc:language>
  </metadata>
  <manifest>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
    <item id="ch1" href="Text/ch01.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch2" href="Text/ch02.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch3" href="Text/ch03.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch4" href="Text/ch04.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="ch1"/>
    <itemref idref="ch2"/>
    <itemref idref="ch3"/>
    <itemref idref="ch4"/>
  </spine>
</package>
"""
    toc_ncx = """<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <navMap>
    <navPoint id="np1" playOrder="1">
      <navLabel><text>الجزء الأول</text></navLabel>
      <content src="Text/ch01.xhtml"/>
    </navPoint>
    <navPoint id="np4" playOrder="4">
      <navLabel><text>الجزء الرابع</text></navLabel>
      <content src="Text/ch04.xhtml"/>
    </navPoint>
  </navMap>
</ncx>
"""
    ch1_html = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><title>حرف الألف</title></head>
<body>
  <span class="PageNumber">1/245</span>
  <h1>101 - أبان بن أبي عياش</h1>
  <p>متروك الحديث قال يحيى بن معين ليس بشيء وقال أحمد متروك الحديث.</p>
  <span class="PageNumber">1/246</span>
  <p>تابع ترجمة أبان بن أبي عياش وذكر أقوال النقاد في جرحه.</p>
</body></html>
"""
    ch2_html = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><title>حرف الباء</title></head>
<body>
  <p>(2/110)</p>
  <h2>202 - بكر بن خنيس الكوفي</h2>
  <p>صدوق له أغلاط قال النسائي ليس بالقوي وقال الدارقطني متروك.</p>
</body></html>
"""
    ch3_html = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><title>حرف الجيم</title></head>
<body>
  <p>ج 3 ص 45</p>
  <h2>303 - جابر بن يزيد الجعفي</h2>
  <p>رافضي متروك الحديث عند جمهور أئمة الجرح والتعديل.</p>
</body></html>
"""
    ch4_html = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><title>حرف الدال</title></head>
<body>
  <h1>الجزء الرابع</h1>
  <h2>404 - داود بن المحبر</h2>
  <p>كذاب وضع كتاب العقل قال أبو حاتم ذاهب الحديث غير ثقة.</p>
</body></html>
"""
    with zipfile.ZipFile(target_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", container_xml)
        zf.writestr("OEBPS/content.opf", opf_xml)
        zf.writestr("OEBPS/toc.ncx", toc_ncx)
        zf.writestr("OEBPS/Text/ch01.xhtml", ch1_html)
        zf.writestr("OEBPS/Text/ch02.xhtml", ch2_html)
        zf.writestr("OEBPS/Text/ch03.xhtml", ch3_html)
        zf.writestr("OEBPS/Text/ch04.xhtml", ch4_html)


class _FakeUploadFile:
    """Async UploadFile stub for testing 1 MB chunked streaming & close() guarantees."""

    def __init__(self, filename: str, payload: bytes):
        self.filename = filename
        self._payload = payload
        self._offset = 0
        self.closed = False
        self.read_calls: List[int] = []

    async def read(self, size: int = -1) -> bytes:
        self.read_calls.append(size)
        if self._offset >= len(self._payload):
            return b""
        if size is None or size < 0:
            chunk = self._payload[self._offset:]
            self._offset = len(self._payload)
            return chunk
        chunk = self._payload[self._offset:self._offset + size]
        self._offset += len(chunk)
        return chunk

    async def close(self) -> None:
        self.closed = True


class TestTurathShamelaVolumeDetection(unittest.TestCase):
    def test_combined_vol_page_markers(self):
        self.assertEqual(detect_volume_and_page_marker("1/245", is_page_span=True), (1, 245))
        self.assertEqual(detect_volume_and_page_marker("(2/110)"), (2, 110))
        self.assertEqual(detect_volume_and_page_marker("[3/45]"), (3, 45))
        self.assertEqual(detect_volume_and_page_marker("١٢ / ٣٤٥", is_page_span=True), (12, 345))
        self.assertEqual(detect_volume_and_page_marker("35/512", is_page_span=True), (35, 512))

    def test_shamela_explicit_vol_page_markers(self):
        self.assertEqual(detect_volume_and_page_marker("ج 3 ص 45"), (3, 45))
        self.assertEqual(detect_volume_and_page_marker("[ج: ٥ / ص: ٢٢٠]"), (5, 220))
        self.assertEqual(detect_volume_and_page_marker("الجزء 2 صفحة 14"), (2, 14))
        self.assertEqual(detect_volume_and_page_marker("المجلد 11 ص 88"), (11, 88))

    def test_arabic_ordinal_volume_names(self):
        self.assertEqual(detect_arabic_ordinal_volume("الجزء الأول"), 1)
        self.assertEqual(detect_arabic_ordinal_volume("الجزء الرابع"), 4)
        self.assertEqual(detect_arabic_ordinal_volume("المجلد الحادي عشر"), 11)
        self.assertEqual(detect_arabic_ordinal_volume("الجزء الخامس والعشرون"), 25)
        self.assertEqual(detect_arabic_ordinal_volume("الجزء الخامس والثلاثون"), 35)
        self.assertEqual(detect_volume_and_page_marker("الجزء الرابع", is_heading=True), (4, None))

    def test_page_only_and_non_marker_prose(self):
        self.assertEqual(detect_volume_and_page_marker("245", is_page_span=True), (None, 245))
        self.assertEqual(detect_volume_and_page_marker("ص: 128", is_page_span=True), (None, 128))
        self.assertEqual(
            detect_volume_and_page_marker("روى عن مالك بن أنس وسفيان الثوري وشعبة بن الحجاج"),
            (None, None),
        )


class TestStreamingChapterParserAndEpubSpine(unittest.TestCase):
    def test_multi_volume_streaming_spine_and_toc(self):
        fd, epub_path = tempfile.mkstemp(suffix=".epub")
        os.close(fd)
        try:
            _build_synthetic_multi_volume_epub(epub_path)
            with zipfile.ZipFile(epub_path, "r") as zf:
                opf_path = _find_opf_path(zf)
                self.assertEqual(opf_path, "OEBPS/content.opf")
                spine_files, toc_map = _parse_opf_spine_and_toc(zf, opf_path)
                self.assertEqual(
                    spine_files,
                    [
                        "OEBPS/Text/ch01.xhtml",
                        "OEBPS/Text/ch02.xhtml",
                        "OEBPS/Text/ch03.xhtml",
                        "OEBPS/Text/ch04.xhtml",
                    ],
                )
                self.assertIn("OEBPS/Text/ch01.xhtml", toc_map)
                self.assertIn("OEBPS/Text/ch04.xhtml", toc_map)

                current_vol = 1
                current_pg: Optional[int] = None
                all_segments = []
                for idx, member in enumerate(spine_files, start=1):
                    raw_html = zf.read(member).decode("utf-8")
                    segs, current_vol, current_pg, _ = parse_chapter_streaming(
                        raw_html=raw_html,
                        current_volume=current_vol,
                        current_page=current_pg,
                        is_multi_volume=True,
                        toc_heading=toc_map.get(member),
                        chapter_index=idx,
                    )
                    all_segments.extend(segs)

                detected_vols = {seg["volume_number"] for seg in all_segments}
                self.assertEqual(detected_vols, {1, 2, 3, 4})

                # Volume 4 switched via heading without explicit page number -> should NOT inherit vol 3 page 45
                vol4_segs = [s for s in all_segments if s["volume_number"] == 4]
                self.assertTrue(vol4_segs)
                self.assertIsNone(vol4_segs[0]["printed_page_number"])
        finally:
            if os.path.exists(epub_path):
                os.unlink(epub_path)

    def test_single_volume_mode_preserves_explicit_volume(self):
        fd, epub_path = tempfile.mkstemp(suffix=".epub")
        os.close(fd)
        try:
            _build_synthetic_multi_volume_epub(epub_path)
            with zipfile.ZipFile(epub_path, "r") as zf:
                opf_path = _find_opf_path(zf)
                spine_files, toc_map = _parse_opf_spine_and_toc(zf, opf_path)
                current_vol = 7
                current_pg: Optional[int] = None
                all_segments = []
                for idx, member in enumerate(spine_files, start=1):
                    raw_html = zf.read(member).decode("utf-8")
                    segs, current_vol, current_pg, _ = parse_chapter_streaming(
                        raw_html=raw_html,
                        current_volume=current_vol,
                        current_page=current_pg,
                        is_multi_volume=False,
                        toc_heading=toc_map.get(member),
                        chapter_index=idx,
                    )
                    all_segments.extend(segs)

                self.assertEqual({seg["volume_number"] for seg in all_segments}, {7})
        finally:
            if os.path.exists(epub_path):
                os.unlink(epub_path)

    def test_automatic_page_reset_fallback_and_no_double_increment(self):
        # Chapter 1: Volume 1 progresses from page 1 to page 45, then resets to page 1 (Arabic-Indic '١')
        # without any volume heading -> automatic fallback must increment volume to 2.
        ch1 = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><body>
  <span epub:type="pagebreak" id="page_1" title="1"/>
  <p>مقدمة الجزء الأول في الجرح والتعديل.</p>
  <span epub:type="pagebreak" id="page_45" title="45"/>
  <p>آخر ترجمة في الجزء الأول من الكتاب.</p>
  <span class="PageNumber">١</span>
  <p>أول ترجمة في الجزء الثاني بعد رجوع الترقيم إلى واحد.</p>
</body></html>
"""
        segs1, cur_vol, cur_pg, _ = parse_chapter_streaming(
            raw_html=ch1,
            current_volume=1,
            current_page=None,
            is_multi_volume=True,
            chapter_index=1,
        )
        self.assertEqual(cur_vol, 2)
        self.assertEqual(cur_pg, 1)
        self.assertEqual([s["volume_number"] for s in segs1], [1, 1, 2])
        self.assertEqual([s["printed_page_number"] for s in segs1], [1, 45, 1])

        # Chapter 2: Volume 2 advances to page 30, then explicit heading "الجزء الثالث" switches
        # to volume 3 followed immediately by page 1 -> MUST NOT double-increment to volume 4!
        ch2 = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><body>
  <footer>2/30</footer>
  <p>صفحة ثلاثون من الجزء الثاني.</p>
  <h1>الجزء الثالث</h1>
  <span class="PageNumber">1</span>
  <p>أول صفحة في الجزء الثالث مع عنوان صريح.</p>
</body></html>
"""
        segs2, cur_vol, cur_pg, _ = parse_chapter_streaming(
            raw_html=ch2,
            current_volume=cur_vol,
            current_page=cur_pg,
            is_multi_volume=True,
            chapter_index=2,
        )
        self.assertEqual(cur_vol, 3)
        self.assertEqual(cur_pg, 1)
        self.assertEqual({s["volume_number"] for s in segs2}, {2, 3})

        # Chapter 3: Small preface reset (page 4 -> page 1, <= 10) must NOT falsely bump volume!
        ch3 = """<!DOCTYPE html>
<html lang="ar" dir="rtl"><body>
  <span class="PageNumber">4</span>
  <p>مقدمة قصيرة في الصفحة الرابعة.</p>
  <span class="PageNumber">1</span>
  <p>بداية المتن بعد مقدمة قصيرة من أربع صفحات.</p>
</body></html>
"""
        segs3, cur_vol, cur_pg, _ = parse_chapter_streaming(
            raw_html=ch3,
            current_volume=cur_vol,
            current_page=cur_pg,
            is_multi_volume=True,
            chapter_index=3,
        )
        self.assertEqual(cur_vol, 3)
        self.assertEqual(cur_pg, 1)
        self.assertEqual({s["volume_number"] for s in segs3}, {3})

        # Single-volume mode (is_multi_volume=False) must NEVER increment volume on page reset
        segs_single, sv, sp, _ = parse_chapter_streaming(
            raw_html=ch1,
            current_volume=5,
            current_page=None,
            is_multi_volume=False,
            chapter_index=1,
        )
        self.assertEqual(sv, 5)
        self.assertEqual(sp, 1)
        self.assertEqual({s["volume_number"] for s in segs_single}, {5})

    def test_progress_payload_and_serializer(self):
        raw = build_progress_payload(
            is_multi_volume=True,
            volumes_detected=12,
            detected_volumes=list(range(1, 13)),
            current_volume=12,
            chapters_processed=50,
            total_chapters=100,
            pages_indexed=1250,
            entries_indexed=3400,
            has_epub=True,
            has_pdf=False,
            message="Indexing volume 12",
        )
        parsed = parse_progress_payload(raw)
        self.assertEqual(parsed["volumes_detected"], 12)
        self.assertEqual(parsed["chapters_processed"], 50)
        self.assertEqual(parsed["total_chapters"], 100)
        self.assertEqual(parsed["pages_indexed"], 1250)

        dummy_job = type(
            "DummyJob",
            (),
            {
                "id": "job-123",
                "book_id": "mizan-al-itidal",
                "volume_id": None,
                "status": "processing",
                "processing_log": raw,
                "error_log": None,
                "total_pages_detected": 100,
                "pages_processed": 1250,
                "statements_extracted": 3400,
                "started_at": None,
                "completed_at": None,
                "created_at": None,
                "updated_at": None,
            },
        )()
        serialized = serialize_job_status(dummy_job)
        self.assertEqual(serialized["job_id"], "job-123")
        self.assertEqual(serialized["status"], "processing")
        self.assertEqual(serialized["volumes_detected"], 12)
        self.assertEqual(serialized["progress_percent"], 50)
        self.assertEqual(serialized["pages_indexed"], 1250)
        self.assertIsNone(serialized["error_message"])

    def test_stream_upload_to_tmp_chunks_and_magic_validation(self):
        payload = b"PK\x03\x04" + (b"A" * (2 * 1024 * 1024 + 123))
        fake_upload = _FakeUploadFile("../../evil/mizan.epub", payload)
        tmp_path, total_bytes, sha256_hex, orig_name = asyncio.run(
            stream_upload_to_tmp(
                fake_upload,
                suffix=".epub",
                expected_magic=b"PK",
                file_label="EPUB",
            )
        )
        try:
            self.assertTrue(fake_upload.closed)
            self.assertEqual(total_bytes, len(payload))
            self.assertEqual(sha256_hex, hashlib.sha256(payload).hexdigest())
            self.assertEqual(orig_name, "mizan.epub")
            self.assertTrue(os.path.isfile(tmp_path))
            # Must read in 1 MB chunks, never a single unbounded read
            self.assertTrue(all(sz == 1024 * 1024 for sz in fake_upload.read_calls))
            self.assertGreaterEqual(len(fake_upload.read_calls), 3)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        # Invalid magic header must fail and close UploadFile without leaving temp files behind
        bad_upload = _FakeUploadFile("fake.epub", b"NOT_A_ZIP_HEADER")
        with self.assertRaises(Exception):
            asyncio.run(
                stream_upload_to_tmp(
                    bad_upload,
                    suffix=".epub",
                    expected_magic=b"PK",
                    file_label="EPUB",
                )
            )
        self.assertTrue(bad_upload.closed)


class TestAdminPortalHtmlAndDatabaseConfig(unittest.TestCase):
    def test_admin_portal_html_features_and_legacy_compat(self):
        html = _ADMIN_PORTAL_HTML
        # EPUB multi-volume checkbox, 202 polling, and dedicated EPUB endpoint
        self.assertIn("Combined Multi-Volume EPUB (Auto-detect all volumes)", html)
        self.assertIn('name="is_multi_volume"', html)
        self.assertIn('const EPUB_UPLOAD_ENDPOINT = "/api/v1/admin/pdf/epub/upload";', html)
        self.assertIn('const PDF_LIBRARY_ENDPOINT = "/api/v1/admin/pdf/library";', html)
        self.assertIn("/api/v1/admin/jobs/", html)
        self.assertIn("POLL_INTERVAL_MS = 3000", html)

        # PDF file input MUST NOT block EPUB submission with HTML `required`
        pdf_input_match = re.search(r'<input[^>]*id="pdfFile"[^>]*>', html)
        self.assertIsNotNone(pdf_input_match)
        self.assertNotIn("required", pdf_input_match.group(0).lower())

        # Legacy assertions preserved for test_google_drive_and_admin_web.py
        self.assertIn("Search Index EPUB (.epub)", html)
        self.assertIn("Customer Library PDF (.pdf)", html)
        self.assertIn("/api/v1/admin/pdf/epub/upload", html)
        self.assertIn("/api/v1/admin/pdf/library", html)
        self.assertIn('dir="rtl"', html)

        # Security safeguards: no innerHTML, no localStorage/sessionStorage token persistence
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("localStorage.", html)
        self.assertNotIn("sessionStorage.", html)

    def test_database_neon_pool_settings_present(self):
        db_src = Path("backend/database.py").read_text(encoding="utf-8")
        self.assertIn("pool_pre_ping=True", db_src)
        self.assertIn("pool_recycle=240", db_src)
        self.assertIn("pool_use_lifo=True", db_src)
        self.assertIn("def create_worker_session", db_src)


@unittest.skipUnless(_HAS_SQLALCHEMY, "SQLAlchemy not installed in this Python runtime")
class TestStreamingWorkerEndToEnd(unittest.TestCase):
    def setUp(self):
        from backend.database import Base
        from backend.models.book import Book, BookPage, BookVolume  # noqa: F401
        from backend.models.index_job import IndexJob  # noqa: F401
        from backend.models.narrator_ref import NarratorRef  # noqa: F401

        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        self.SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

    def tearDown(self):
        self.engine.dispose()

    def test_multi_volume_epub_only_worker_and_cleanup(self):
        from backend.models.book import Book, BookPage, BookVolume
        from backend.models.index_job import IndexJob
        from backend.models.narrator_ref import NarratorRef

        db = self.SessionFactory()
        book = Book(
            id="mizan-al-itidal",
            slug="mizan-al-itidal",
            title_arabic="ميزان الاعتدال في نقد الرجال",
            title_english="Mizan al-I'tidal",
            author_arabic="شمس الدين الذهبي",
            author_english="Al-Dhahabi",
            total_volumes=1,
            is_verified=False,
        )
        job = IndexJob(
            id="job-multi-001",
            book_id=book.id,
            status="queued",
            processing_log=build_progress_payload(is_multi_volume=True, has_epub=True, has_pdf=False),
        )
        db.add(book)
        db.add(job)
        db.commit()
        db.close()

        fd, epub_tmp = tempfile.mkstemp(suffix=".epub")
        os.close(fd)
        _build_synthetic_multi_volume_epub(epub_tmp)

        process_admin_upload_job(
            job_id="job-multi-001",
            book_id="mizan-al-itidal",
            is_multi_volume=True,
            volume_number=None,
            epub_tmp_path=epub_tmp,
            epub_original_filename="mizan_combined.epub",
            pdf_tmp_path=None,
            session_factory=self.SessionFactory,
        )

        # Temp file must be unconditionally deleted in finally
        self.assertFalse(os.path.exists(epub_tmp))

        verify_db = self.SessionFactory()
        try:
            job_row = verify_db.query(IndexJob).filter(IndexJob.id == "job-multi-001").first()
            self.assertIsNotNone(job_row)
            status_dict = serialize_job_status(job_row)
            self.assertEqual(status_dict["status"], "completed")
            self.assertEqual(status_dict["volumes_detected"], 4)
            self.assertEqual(status_dict["detected_volumes"], [1, 2, 3, 4])
            self.assertEqual(status_dict["chapters_processed"], 4)
            self.assertEqual(status_dict["total_chapters"], 4)
            self.assertGreaterEqual(status_dict["pages_indexed"], 5)
            self.assertGreaterEqual(status_dict["entries_indexed"], 4)

            vols = (
                verify_db.query(BookVolume)
                .filter(BookVolume.book_id == "mizan-al-itidal")
                .order_by(BookVolume.volume_number.asc())
                .all()
            )
            self.assertEqual([v.volume_number for v in vols], [1, 2, 3, 4])
            for v in vols:
                self.assertIsNone(v.pdf_storage_path)
                self.assertIsNone(v.gcs_object_name)
                self.assertIsNone(v.pdf_sha256)
                self.assertIsNone(v.pdf_processing_status)
                self.assertEqual(v.epub_processing_status, "INDEXED")

            pages_count = verify_db.query(BookPage).filter(BookPage.book_id == "mizan-al-itidal").count()
            refs_count = verify_db.query(NarratorRef).filter(
                NarratorRef.book_title == "ميزان الاعتدال في نقد الرجال"
            ).count()
            self.assertGreaterEqual(pages_count, 5)
            self.assertGreaterEqual(refs_count, 4)
        finally:
            verify_db.close()

    def test_worker_records_failed_status_and_cleans_tmp_on_corrupt_epub(self):
        from backend.models.book import Book
        from backend.models.index_job import IndexJob

        db = self.SessionFactory()
        book = Book(
            id="corrupt-book",
            slug="corrupt-book",
            title_arabic="كتاب تالف",
            title_english="Corrupt Book",
            author_arabic="مؤلف",
            author_english="Author",
            total_volumes=1,
            is_verified=False,
        )
        job = IndexJob(
            id="job-fail-001",
            book_id=book.id,
            status="queued",
            processing_log=build_progress_payload(is_multi_volume=True, has_epub=True),
        )
        db.add(book)
        db.add(job)
        db.commit()
        db.close()

        fd, bad_tmp = tempfile.mkstemp(suffix=".epub")
        os.close(fd)
        with open(bad_tmp, "wb") as fh:
            fh.write(b"PK_CORRUPT_NOT_A_REAL_ZIP")

        process_admin_upload_job(
            job_id="job-fail-001",
            book_id="corrupt-book",
            is_multi_volume=True,
            epub_tmp_path=bad_tmp,
            session_factory=self.SessionFactory,
        )

        self.assertFalse(os.path.exists(bad_tmp))

        verify_db = self.SessionFactory()
        try:
            job_row = verify_db.query(IndexJob).filter(IndexJob.id == "job-fail-001").first()
            self.assertIsNotNone(job_row)
            self.assertEqual(job_row.status, "failed")
            self.assertTrue(job_row.error_log and "ValueError" in job_row.error_log)
        finally:
            verify_db.close()


if __name__ == "__main__":
    unittest.main()
