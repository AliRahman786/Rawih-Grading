import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from typing import Dict
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.abspath("."))

from backend.database import Base
from backend.models.book import Book, BookPage, BookVolume
from backend.models.narrator import Narrator
from backend.models.statement import Citation, ScholarlyStatement
from backend.schemas.epub import EpubUploadResponse
from backend.services.citation_connection_service import CitationConnectionService
from backend.services.epub_service import EpubService
from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.search_engine import NarratorSearchEngine
from backend.services.storage_service import StorageService
from backend.tests.sample_pdf_factory import create_minimal_pdf_bytes


class _InMemoryGcsBlob:
    """
    Stateful Google Cloud Storage Blob adapter for verifying real GCS client calls,
    object prefixes (`search-data/` vs `digital-library/`), private access, V4 signed URLs,
    and post-upload existence/byte verification.
    """
    def __init__(self, bucket_name: str, name: str, store: Dict[str, bytes], meta_store: Dict[str, dict]):
        self.bucket_name = bucket_name
        self.name = name
        self._store = store
        self._meta_store = meta_store
        self.metadata = {}
        self.content_type = None
        self.is_public = False

    def upload_from_string(self, data: bytes, content_type: str = None):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self._store[self.name] = bytes(data)
        self.content_type = content_type
        self._meta_store[self.name] = {
            "content_type": content_type,
            "metadata": dict(self.metadata or {}),
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "is_public": self.is_public,
        }

    def exists(self) -> bool:
        return self.name in self._store

    def download_as_bytes(self) -> bytes:
        if self.name not in self._store:
            raise FileNotFoundError(self.name)
        return self._store[self.name]

    def delete(self):
        self._store.pop(self.name, None)
        self._meta_store.pop(self.name, None)

    def generate_signed_url(self, version: str = "v4", expiration=None, method: str = "GET") -> str:
        sig = hashlib.sha256(f"{self.bucket_name}/{self.name}:{version}:{method}".encode("utf-8")).hexdigest()[:24]
        return f"https://storage.googleapis.com/{self.bucket_name}/{self.name}?X-Goog-Algorithm=GOOG4-RSA-SHA256&X-Goog-Signature={sig}"


class _InMemoryGcsBucket:
    def __init__(self, name: str, blobs: Dict[str, bytes], meta_store: Dict[str, dict]):
        self.name = name
        self._blobs = blobs
        self._meta_store = meta_store

    def blob(self, object_name: str) -> _InMemoryGcsBlob:
        return _InMemoryGcsBlob(self.name, object_name, self._blobs, self._meta_store)


class _InMemoryGcsClient:
    def __init__(self, project: str = None, buckets: Dict[str, Dict[str, bytes]] = None, metas: Dict[str, Dict[str, dict]] = None):
        self.project = project
        self.buckets = buckets if buckets is not None else {}
        self.metas = metas if metas is not None else {}

    def bucket(self, name: str) -> _InMemoryGcsBucket:
        return _InMemoryGcsBucket(
            name,
            self.buckets.setdefault(name, {}),
            self.metas.setdefault(name, {}),
        )


def create_in_memory_epub_bytes(
    title: str = "تهذيب التهذيب",
    author: str = "ابن حجر العسقلاني",
    chapters: list[dict] = None
) -> bytes:
    """
    Constructs a valid EPUB 3 document in memory with standard container.xml,
    content.opf, and XHTML chapters containing headings and printed page break tags.
    """
    if chapters is None:
        chapters = [
            {
                "filename": "chap1.xhtml",
                "content": """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ar" dir="rtl">
<head><title>باب الألف</title></head>
<body>
<h1>باب الألف من أسماء الرواة</h1>
<span epub:type="pagebreak" id="page_45" title="45"/>
<h2>ترجمة سفيان بن سعيد الثوري</h2>
<p>سفيان بن سعيد بن مسروق الثوري، الإمام الحجة، أمير المؤمنين في الحديث. قال يحيى بن معين: سفيان الثوري ثقة ثبت حجة لا يسأل عن مثله.</p>
<span epub:type="pagebreak" id="page_46" title="46"/>
<p>وقال أحمد بن حنبل: لا يتقدمه في قلبي أحد. ولد سنة سبع وتسعين ومات سنة إحدى وستين ومائة.</p>
</body>
</html>"""
            },
            {
                "filename": "chap2.xhtml",
                "content": """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ar" dir="rtl">
<head><title>باب الحاء</title></head>
<body>
<h1>باب الحاء المهملة</h1>
<h2>حماد بن سلمة البصري</h2>
<p>[ص: 112] حماد بن سلمة بن دينار البصري، ثقة عابد، أثبت الناس في ثابت البناني.</p>
</body>
</html>"""
            }
        ]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # 1. mimetype (must be uncompressed at start of zip)
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)

        # 2. META-INF/container.xml
        container_xml = """<?xml version="1.0" encoding="utf-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>"""
        zf.writestr("META-INF/container.xml", container_xml)

        # 3. OEBPS/content.opf
        manifest_items = []
        spine_items = []
        for i, ch in enumerate(chapters):
            item_id = f"item_{i+1}"
            manifest_items.append(f'<item id="{item_id}" href="{ch["filename"]}" media-type="application/xhtml+xml"/>')
            spine_items.append(f'<itemref idref="{item_id}"/>')

        manifest_str = "\n        ".join(manifest_items)
        spine_str = "\n        ".join(spine_items)
        opf_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
        <dc:title>{title}</dc:title>
        <dc:creator>{author}</dc:creator>
        <dc:language>ar</dc:language>
        <dc:identifier id="pub-id">urn:uuid:12345-rawih-epub</dc:identifier>
    </metadata>
    <manifest>
        {manifest_str}
    </manifest>
    <spine>
        {spine_str}
    </spine>
</package>"""
        zf.writestr("OEBPS/content.opf", opf_xml)

        # 4. Chapters
        for ch in chapters:
            zf.writestr(f"OEBPS/{ch['filename']}", ch["content"])

    return buf.getvalue()


class TestEpubAndCustomerLibrarySeparation(unittest.TestCase):
    """
    Verifies the complete EPUB & PDF Storage Architecture Repair:
    1. Upload an EPUB.
    2. Verify its original file exists in GCS under `search-data/`.
    3. Verify extracted content (Arabic text, chapter headings, printed pages) is searchable.
    4. Upload the corresponding PDF.
    5. Verify its original file exists in GCS under `digital-library/`.
    6. Verify the PDF is accessible in the customer library via a secure signed URL.
    7. Verify PDF content never enters the search index.
    8. Verify EPUB metadata remains unchanged after PDF upload.
    9. Verify PDF metadata remains unchanged after EPUB upload.
    10. Test repeated uploads, existing volumes, and Alembic migration 005.
    """

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.SessionLocal()
        self.gcs_buckets: Dict[str, Dict[str, bytes]] = {}
        self.gcs_metas: Dict[str, Dict[str, dict]] = {}
        StorageService._gcs_client_factory = lambda project=None: _InMemoryGcsClient(
            project=project,
            buckets=self.gcs_buckets,
            metas=self.gcs_metas,
        )
        # Seed test narrator
        self.narrator = Narrator(
            id="narrator_sufyan_thawri",
            canonical_name_arabic="سفيان الثوري",
            canonical_name_english="Sufyan al-Thawri",
            kunya_arabic="أبو عبد الله",
            tabaqah="Tabi' al-Tabi'in",
            death_year_hijri=161,
            normalized_search_name="سفيان الثوري"
        )
        self.db.add(self.narrator)
        self.db.commit()

    def tearDown(self):
        StorageService._gcs_client_factory = None
        self.db.rollback()
        self.db.query(Citation).delete()
        self.db.query(ScholarlyStatement).delete()
        self.db.query(BookPage).delete()
        self.db.query(BookVolume).delete()
        self.db.query(Book).delete()
        self.db.query(Narrator).delete()
        self.db.commit()
        self.db.close()

    def test_01_epub_parser_extracts_chapters_and_printed_pages(self):
        epub_data = create_in_memory_epub_bytes()
        validation = EpubService.validate_and_extract_epub(epub_data)
        metadata = validation.metadata
        pages = validation.pages

        self.assertEqual(metadata.title, "تهذيب التهذيب")
        self.assertEqual(metadata.creator, "ابن حجر العسقلاني")
        self.assertEqual(validation.status, "ACCEPTED")
        self.assertGreaterEqual(validation.total_pages, 2)

        # Validate printed page numbers
        printed_pages = [p.printed_page_number for p in pages if p.printed_page_number]
        self.assertIn(45, printed_pages)
        self.assertIn(46, printed_pages)
        self.assertIn(112, printed_pages)

        # Validate chapter headings
        headings = [p.chapter_title for p in pages if p.chapter_title]
        self.assertTrue(any("الألف" in h for h in headings))
        self.assertTrue(any("الحاء" in h for h in headings))

    def test_02_epub_indexing_pipeline_populates_search_engine_and_gcs(self):
        """EPUB volume is uploaded to GCS under search-data/ and indexed exclusively with extraction_method='EPUB'."""
        epub_data = create_in_memory_epub_bytes()
        expected_epub_sha = hashlib.sha256(epub_data).hexdigest()

        res = BookIndexingPipeline.index_epub_volume(
            db=self.db,
            epub_bytes=epub_data,
            book_id="book_tahdhib",
            volume_number=1,
            title_arabic="تهذيب التهذيب",
            title_english="Tahdhib al-Tahdhib",
            author_arabic="ابن حجر العسقلاني",
            author_english="Ibn Hajar al-Asqalani",
            filename="tahdhib_vol1.epub",
        )

        self.assertEqual(res.status, "INDEXED")
        self.assertGreater(res.total_pages_indexed, 0)
        self.assertEqual(res.chapters_indexed, 2)
        self.assertIsNotNone(res.epub_storage_uri)
        self.assertTrue(res.epub_gcs_object_name.startswith("search-data/book_tahdhib/vol_1/"))
        self.assertEqual(res.epub_sha256, expected_epub_sha)
        self.assertEqual(res.epub_file_size_bytes, len(epub_data))

        # Verify original EPUB file exists in GCS and matches exact bytes
        self.assertTrue(
            StorageService.verify_stored_epub_object(
                book_id="book_tahdhib",
                volume_number=1,
                expected_sha256=expected_epub_sha,
                db=self.db,
            )
        )
        stored_epub_bytes = StorageService.read_epub_bytes("book_tahdhib", 1, db=self.db)
        self.assertEqual(stored_epub_bytes, epub_data)

        # Verify pages and chapter titles in database
        pages = self.db.query(BookPage).filter(BookPage.book_id == "book_tahdhib").all()
        self.assertGreater(len(pages), 0)
        for pg in pages:
            self.assertEqual(pg.extraction_method, "EPUB")
            self.assertTrue(pg.is_text_layer_valid)
            self.assertIsNotNone(pg.chapter_title)

        # Verify search engine finds the narrator from the indexed EPUB
        search_res = NarratorSearchEngine.execute_search(
            db=self.db,
            query="سفيان الثوري",
            book_id="book_tahdhib",
            limit=5
        )
        self.assertGreater(search_res.total_narrators_matched, 0)
        matched = search_res.results[0]
        self.assertEqual(matched.narrator.id, "narrator_sufyan_thawri")
        self.assertGreater(len(matched.references), 0)
        first_ref = matched.references[0]
        self.assertEqual(first_ref.book_id, "book_tahdhib")
        self.assertIn(first_ref.printed_page_number, [45, 46])

    def test_03_customer_library_pdf_does_not_index_or_ocr(self):
        """PDF stored in customer reading library is uploaded to GCS under digital-library/, has NO pages indexed, and performs NO OCR."""
        dummy_pdf = create_minimal_pdf_bytes([
            "صفحة ١\nنص خاص بنسخة القراءة المصورة فقط ولا يدخل محرك البحث أبداً: عبارة فريدة للمكتبة 998877"
        ])
        expected_pdf_sha = hashlib.sha256(dummy_pdf).hexdigest()

        vol = BookIndexingPipeline.save_pdf_to_customer_library(
            db=self.db,
            pdf_bytes=dummy_pdf,
            book_id="book_customer_library_only",
            volume_number=1,
            title_arabic="تاريخ بغداد",
            title_english="Tarikh Baghdad",
            author_arabic="الخطيب البغدادي",
            author_english="Al-Khatib al-Baghdadi",
            filename="tarikh_baghdad_vol1.pdf"
        )

        self.assertEqual(vol.processing_status, "READY")
        self.assertEqual(vol.pdf_processing_status, "READY")
        self.assertIsNotNone(vol.pdf_storage_path)
        self.assertTrue(vol.gcs_object_name.startswith("digital-library/book_customer_library_only/vol_1/"))
        self.assertEqual(vol.pdf_sha256, expected_pdf_sha)

        # Verify original PDF exists in GCS under digital-library/
        self.assertTrue(
            StorageService.verify_stored_object(
                book_id="book_customer_library_only",
                volume_number=1,
                expected_sha256=expected_pdf_sha,
                db=self.db,
                volume=vol,
            )
        )
        self.assertEqual(StorageService.read_pdf_bytes("book_customer_library_only", 1, db=self.db, volume=vol), dummy_pdf)

        # Ensure ZERO pages were indexed into book_pages for search
        indexed_pages = self.db.query(BookPage).filter(BookPage.book_id == "book_customer_library_only").count()
        self.assertEqual(indexed_pages, 0)

        # Ensure searching for text inside the PDF returns 0 matches
        search_res = NarratorSearchEngine.execute_search(
            db=self.db,
            query="عبارة فريدة للمكتبة",
            book_id="book_customer_library_only",
        )
        self.assertEqual(search_res.total_references_found, 0)

        # Verify customer library listing and signed V4 GCS URL
        cust_books = CitationConnectionService.get_customer_library_books(self.db)
        matched_book = next((b for b in cust_books if b.book_id == "book_customer_library_only"), None)
        self.assertIsNotNone(matched_book)
        self.assertTrue(matched_book.has_pdf_copies)
        self.assertEqual(len(matched_book.available_volumes), 1)
        vol_entry = matched_book.available_volumes[0]
        self.assertTrue(vol_entry.has_pdf)
        self.assertIn("digital-library/book_customer_library_only/vol_1/", vol_entry.pdf_url)
        self.assertIn("X-Goog-Signature=", vol_entry.pdf_url)

    def test_04_citation_connection_resolves_page_with_uncertainty_guard(self):
        """Citation connection distinguishes printed pages and flags uncertain mappings."""
        book = Book(
            id="book_citation_test",
            slug="al-jarh-wa-al-tadil",
            title_arabic="الجرح والتعديل",
            title_english="Al-Jarh wa al-Ta'dil",
            author_arabic="ابن أبي حاتم الرازي",
            author_english="Ibn Abi Hatim",
            total_volumes=9
        )
        volume = BookVolume(
            id="vol_citation_1",
            book_id=book.id,
            volume_number=1,
            total_pages=400,
            pdf_total_pages=400,
            pdf_storage_path="gs://rawih-books-bucket/digital-library/book_citation_test/vol_1/jarh_v1.pdf",
            gcs_bucket_name="rawih-books-bucket",
            gcs_object_name="digital-library/book_citation_test/vol_1/jarh_v1.pdf",
            storage_backend="google_cloud_storage",
        )
        self.db.add(book)
        self.db.add(volume)
        self.db.commit()

        # Case A: Valid printed page within range
        res_a = CitationConnectionService.resolve_citation(
            db=self.db,
            book_id="book_citation_test",
            volume_number=1,
            printed_page_number=120
        )
        self.assertNotEqual(res_a.mapping_status, "NO_PDF_AVAILABLE")
        self.assertIsNotNone(res_a.pdf_page_number)
        self.assertGreater(res_a.pdf_page_number, 0)
        self.assertIn("#page=120", res_a.pdf_url)

        # Case B: Printed page exceeds volume bound -> must flag UNCERTAIN_MAPPING, not crash or invent
        res_b = CitationConnectionService.resolve_citation(
            db=self.db,
            book_id="book_citation_test",
            volume_number=1,
            printed_page_number=9999
        )
        self.assertEqual(res_b.mapping_status, "UNCERTAIN_MAPPING")
        self.assertIn("exceeds", res_b.warning.lower())

        # Case C: No PDF available for volume
        res_c = CitationConnectionService.resolve_citation(
            db=self.db,
            book_id="book_citation_test",
            volume_number=2,  # Volume 2 doesn't exist
            printed_page_number=50
        )
        self.assertEqual(res_c.mapping_status, "NO_PDF_AVAILABLE")

    def test_05_complete_10_step_bidirectional_storage_isolation_and_repeated_uploads(self):
        """
        Executes all 10 mandatory workflow verification steps:
        1. Upload an EPUB.
        2. Verify its original file exists in GCS (`search-data/`).
        3. Verify extracted content is searchable.
        4. Upload the corresponding PDF (`digital-library/`).
        5. Verify its original file exists in GCS.
        6. Verify the PDF is accessible in the customer library.
        7. Verify PDF content never enters the search index.
        8. Verify EPUB metadata remains unchanged after PDF upload.
        9. Verify PDF metadata remains unchanged after EPUB upload (reverse order & re-upload).
        10. Test repeated uploads and existing volumes.
        """
        epub_v1 = create_in_memory_epub_bytes()
        epub_v1_sha = hashlib.sha256(epub_v1).hexdigest()

        # 1. Upload EPUB for Volume 1
        epub_res = BookIndexingPipeline.index_epub_volume(
            db=self.db,
            epub_bytes=epub_v1,
            book_id="book_bidirectional",
            volume_number=1,
            title_arabic="ميزان الاعتدال",
            title_english="Mizan al-I'tidal",
            author_arabic="شمس الدين الذهبي",
            author_english="Al-Dhahabi",
            filename="mizan_vol1.epub",
        )

        # 2. Verify original EPUB exists in GCS under search-data/
        self.assertTrue(
            StorageService.verify_stored_epub_object(
                book_id="book_bidirectional",
                volume_number=1,
                expected_sha256=epub_v1_sha,
                db=self.db,
            )
        )
        vol_after_epub = (
            self.db.query(BookVolume)
            .filter(BookVolume.book_id == "book_bidirectional", BookVolume.volume_number == 1)
            .first()
        )
        self.assertIsNotNone(vol_after_epub)
        epub_snapshot = {
            "epub_gcs_bucket_name": vol_after_epub.epub_gcs_bucket_name,
            "epub_gcs_object_name": vol_after_epub.epub_gcs_object_name,
            "epub_storage_path": vol_after_epub.epub_storage_path,
            "epub_original_filename": vol_after_epub.epub_original_filename,
            "epub_content_type": vol_after_epub.epub_content_type,
            "epub_storage_backend": vol_after_epub.epub_storage_backend,
            "epub_file_size_bytes": vol_after_epub.epub_file_size_bytes,
            "epub_sha256": vol_after_epub.epub_sha256,
            "epub_total_pages": vol_after_epub.epub_total_pages,
            "epub_chapters_count": vol_after_epub.epub_chapters_count,
            "epub_processing_status": vol_after_epub.epub_processing_status,
            "epub_uploaded_at": vol_after_epub.epub_uploaded_at,
        }
        self.assertTrue(epub_snapshot["epub_gcs_object_name"].startswith("search-data/book_bidirectional/vol_1/"))
        self.assertIsNone(vol_after_epub.pdf_storage_path)

        # 3. Verify extracted EPUB content is searchable
        search_res_1 = NarratorSearchEngine.execute_search(
            db=self.db,
            query="سفيان الثوري",
            book_id="book_bidirectional",
        )
        self.assertGreaterEqual(search_res_1.total_narrators_matched, 1)
        epub_pages_count_before_pdf = (
            self.db.query(BookPage).filter(BookPage.volume_id == vol_after_epub.id).count()
        )
        self.assertEqual(epub_pages_count_before_pdf, epub_res.total_pages_indexed)

        # 4. Upload corresponding Customer Library PDF for Volume 1
        pdf_v1 = create_minimal_pdf_bytes([
            "صفحة ١\nنص مصور خاص بالمكتبة الرقمية فقط عبارتنا السرية 776655",
            "صفحة ٢\nصفحة مصورة ثانية",
            "صفحة ٣\nصفحة مصورة ثالثة",
            "صفحة ٤\nصفحة مصورة رابعة",
            "صفحة ٥\nصفحة مصورة خامسة",
        ])
        pdf_v1_sha = hashlib.sha256(pdf_v1).hexdigest()

        vol_after_pdf = BookIndexingPipeline.save_pdf_to_customer_library(
            db=self.db,
            pdf_bytes=pdf_v1,
            book_id="book_bidirectional",
            volume_number=1,
            title_arabic="ميزان الاعتدال",
            title_english="Mizan al-I'tidal",
            author_arabic="شمس الدين الذهبي",
            author_english="Al-Dhahabi",
            filename="mizan_vol1_scan.pdf",
        )

        # Single canonical BookVolume identity preserved
        self.assertEqual(vol_after_pdf.id, vol_after_epub.id)
        self.assertEqual(
            self.db.query(BookVolume)
            .filter(BookVolume.book_id == "book_bidirectional", BookVolume.volume_number == 1)
            .count(),
            1,
        )

        # 5. Verify original PDF exists in GCS under digital-library/
        self.assertTrue(vol_after_pdf.gcs_object_name.startswith("digital-library/book_bidirectional/vol_1/"))
        self.assertTrue(
            StorageService.verify_stored_object(
                book_id="book_bidirectional",
                volume_number=1,
                expected_sha256=pdf_v1_sha,
                db=self.db,
                volume=vol_after_pdf,
            )
        )
        self.assertEqual(
            StorageService.read_pdf_bytes("book_bidirectional", 1, db=self.db, volume=vol_after_pdf),
            pdf_v1,
        )

        # 6. Verify PDF is accessible in the customer library with accurate PDF page count (5, not EPUB's 3)
        library_books = CitationConnectionService.get_customer_library_books(self.db)
        lib_book = next((b for b in library_books if b.book_id == "book_bidirectional"), None)
        self.assertIsNotNone(lib_book)
        self.assertTrue(lib_book.has_pdf_copies)
        lib_vol = lib_book.available_volumes[0]
        self.assertTrue(lib_vol.has_pdf)
        self.assertEqual(lib_vol.total_pages, 5)
        self.assertEqual(lib_vol.file_size_bytes, len(pdf_v1))
        self.assertEqual(lib_vol.pdf_sha256, pdf_v1_sha)
        self.assertEqual(lib_vol.original_filename, "mizan_vol1_scan.pdf")
        self.assertIn("digital-library/book_bidirectional/vol_1/", lib_vol.pdf_url)

        # 7. Verify PDF content never enters the search index
        pdf_only_search = NarratorSearchEngine.execute_search(
            db=self.db,
            query="عبارتنا السرية",
            book_id="book_bidirectional",
        )
        self.assertEqual(pdf_only_search.total_references_found, 0)
        self.assertEqual(
            self.db.query(BookPage).filter(BookPage.volume_id == vol_after_pdf.id).count(),
            epub_pages_count_before_pdf,
        )

        # 8. Verify EPUB metadata and GCS object remain 100% unchanged after PDF upload
        self.db.refresh(vol_after_pdf)
        for key, expected_val in epub_snapshot.items():
            self.assertEqual(
                getattr(vol_after_pdf, key),
                expected_val,
                f"EPUB metadata field '{key}' was modified during PDF upload!",
            )
        self.assertTrue(
            StorageService.verify_stored_epub_object(
                book_id="book_bidirectional",
                volume_number=1,
                expected_sha256=epub_v1_sha,
                db=self.db,
                volume=vol_after_pdf,
            )
        )
        self.assertEqual(
            StorageService.read_epub_bytes("book_bidirectional", 1, db=self.db, volume=vol_after_pdf),
            epub_v1,
        )

        # Snapshot PDF metadata before re-uploading EPUB
        pdf_snapshot = {
            "gcs_bucket_name": vol_after_pdf.gcs_bucket_name,
            "gcs_object_name": vol_after_pdf.gcs_object_name,
            "pdf_storage_path": vol_after_pdf.pdf_storage_path,
            "original_filename": vol_after_pdf.original_filename,
            "content_type": vol_after_pdf.content_type,
            "storage_backend": vol_after_pdf.storage_backend,
            "file_size_bytes": vol_after_pdf.file_size_bytes,
            "pdf_sha256": vol_after_pdf.pdf_sha256,
            "pdf_total_pages": vol_after_pdf.pdf_total_pages,
            "pdf_processing_status": vol_after_pdf.pdf_processing_status,
            "uploaded_at": vol_after_pdf.uploaded_at,
        }

        # 9 & 10. Upload updated EPUB for the same Volume 1 and verify PDF metadata remains unchanged
        updated_chapters = [
            {
                "filename": "chap1.xhtml",
                "content": """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ar" dir="rtl">
<head></head>
<body>
<span epub:type="pagebreak" id="page_50" title="50"/>
<h1>باب السين المهملة</h1>
<p>سفيان الثوري إمام الحفاظ. قال شعبة بن الحجاج: سفيان الثوري أمير المؤمنين في الحديث ثقة ثبت.</p>
</body>
</html>"""
            }
        ]
        epub_v1_updated = create_in_memory_epub_bytes(chapters=updated_chapters)
        epub_v1_updated_sha = hashlib.sha256(epub_v1_updated).hexdigest()

        epub_res_2 = BookIndexingPipeline.index_epub_volume(
            db=self.db,
            epub_bytes=epub_v1_updated,
            book_id="book_bidirectional",
            volume_number=1,
            title_arabic="ميزان الاعتدال",
            title_english="Mizan al-I'tidal",
            author_arabic="شمس الدين الذهبي",
            author_english="Al-Dhahabi",
            filename="mizan_vol1_revised.epub",
        )
        self.assertEqual(epub_res_2.epub_sha256, epub_v1_updated_sha)
        self.assertEqual(epub_res_2.total_pages_indexed, 1)

        self.db.refresh(vol_after_pdf)
        for key, expected_val in pdf_snapshot.items():
            self.assertEqual(
                getattr(vol_after_pdf, key),
                expected_val,
                f"PDF metadata field '{key}' was modified during EPUB upload!",
            )
        self.assertTrue(
            StorageService.verify_stored_object(
                book_id="book_bidirectional",
                volume_number=1,
                expected_sha256=pdf_v1_sha,
                db=self.db,
                volume=vol_after_pdf,
            )
        )
        self.assertEqual(
            StorageService.read_pdf_bytes("book_bidirectional", 1, db=self.db, volume=vol_after_pdf),
            pdf_v1,
        )

    def test_06_alembic_migration_005_non_destructive_upgrade_and_downgrade(self):
        """
        Verifies Alembic migration 005 (`004 -> 005 -> 004 -> head`) preserves existing
        books, volumes, pages, and backfills pdf_total_pages / epub_total_pages cleanly.
        """
        from alembic import command
        from alembic.config import Config

        with tempfile.TemporaryDirectory() as tmp_dir:
            mig_db_path = os.path.join(tmp_dir, "test_mig_005.sqlite")
            mig_db_url = f"sqlite:///{mig_db_path}"
            old_env_url = os.environ.get("DATABASE_URL")
            os.environ["DATABASE_URL"] = mig_db_url
            try:
                cfg = Config("backend/alembic.ini")
                cfg.set_main_option("script_location", "backend/alembic")
                cfg.set_main_option("sqlalchemy.url", mig_db_url)

                command.upgrade(cfg, "004_ocr_and_indexing_metadata")

                eng = create_engine(mig_db_url)
                with eng.begin() as conn:
                    conn.execute(
                        text(
                            "INSERT INTO books (id, slug, title_arabic, title_english, author_arabic, author_english, total_volumes, is_verified) "
                            "VALUES ('b_mig5', 'mig5-book', 'كتاب', 'Mig5 Book', 'مؤلف', 'Author', 2, 1)"
                        )
                    )
                    conn.execute(
                        text(
                            "INSERT INTO book_volumes (id, book_id, volume_number, total_pages, pdf_storage_path, content_type, storage_backend, file_size_bytes, processing_status) "
                            "VALUES ('v_mig5_pdf', 'b_mig5', 1, 320, 'gs://rawih-books-bucket/digital-library/b_mig5/vol_1/v1.pdf', 'application/pdf', 'google_cloud_storage', 4096, 'READY')"
                        )
                    )

                command.upgrade(cfg, "head")

                inspector = inspect(eng)
                bv_cols = {c["name"] for c in inspector.get_columns("book_volumes")}
                bp_cols = {c["name"] for c in inspector.get_columns("book_pages")}

                for expected_col in (
                    "pdf_total_pages",
                    "pdf_processing_status",
                    "epub_gcs_bucket_name",
                    "epub_gcs_object_name",
                    "epub_storage_path",
                    "epub_original_filename",
                    "epub_content_type",
                    "epub_storage_backend",
                    "epub_file_size_bytes",
                    "epub_sha256",
                    "epub_total_pages",
                    "epub_chapters_count",
                    "epub_processing_status",
                    "epub_uploaded_at",
                ):
                    self.assertIn(expected_col, bv_cols)
                self.assertIn("chapter_title", bp_cols)

                with eng.connect() as conn:
                    row = conn.execute(
                        text("SELECT pdf_total_pages, pdf_processing_status FROM book_volumes WHERE id = 'v_mig5_pdf'")
                    ).fetchone()
                    self.assertEqual(row[0], 320)
                    self.assertEqual(row[1], "READY")

                command.downgrade(cfg, "004_ocr_and_indexing_metadata")
                command.upgrade(cfg, "head")
                eng.dispose()
            finally:
                if old_env_url is None:
                    os.environ.pop("DATABASE_URL", None)
                else:
                    os.environ["DATABASE_URL"] = old_env_url


if __name__ == "__main__":
    unittest.main()
