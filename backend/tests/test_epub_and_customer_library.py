import asyncio
import io
import os
import sys
import unittest
import zipfile
from sqlalchemy import create_engine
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
        container_xml = """<?xml version="1.0" encoding="UTF-8"?>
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
    Verifies the separation of EPUB Search Engine and PDF Customer Library:
    1. EPUB Search Engine: exclusive source for search & narrator indexing; extracts headings & printed pages.
    2. Customer Library: digital reading only; does not process OCR or index text.
    3. Citation Connection: connects EPUB citations (book, volume, chapter, printed page) to PDF without fabricating coordinates.
    """

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.db = self.SessionLocal()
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

    def test_02_epub_indexing_pipeline_populates_search_engine(self):
        """EPUB volume is indexed exclusively with extraction_method='EPUB'."""
        epub_data = create_in_memory_epub_bytes()
        res = BookIndexingPipeline.index_epub_volume(
            db=self.db,
            epub_bytes=epub_data,
            book_id="book_tahdhib",
            volume_number=1,
            title_arabic="تهذيب التهذيب",
            title_english="Tahdhib al-Tahdhib",
            author_arabic="ابن حجر العسقلاني",
            author_english="Ibn Hajar al-Asqalani"
        )

        self.assertEqual(res.status, "INDEXED")
        self.assertGreater(res.total_pages_indexed, 0)
        self.assertEqual(res.chapters_indexed, 2)

        # Verify pages in database
        pages = self.db.query(BookPage).filter(BookPage.book_id == "book_tahdhib").all()
        self.assertGreater(len(pages), 0)
        for pg in pages:
            self.assertEqual(pg.extraction_method, "EPUB")
            self.assertTrue(pg.is_text_layer_valid)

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
        """PDF stored in customer reading library has NO pages indexed and performs NO OCR."""
        dummy_pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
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
        self.assertIsNotNone(vol.pdf_storage_path)

        # Ensure NO pages were indexed into book_pages for search
        indexed_pages = self.db.query(BookPage).filter(BookPage.book_id == "book_customer_library_only").count()
        self.assertEqual(indexed_pages, 0)

        # Verify customer library listing
        cust_books = CitationConnectionService.get_customer_library_books(self.db)
        self.assertTrue(any(b.book_id == "book_customer_library_only" for b in cust_books))

    def test_04_citation_connection_resolves_page_with_uncertainty_guard(self):
        """Citation connection distinguishes printed pages and flags uncertain mappings."""
        # Setup book with customer PDF volume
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
            pdf_storage_path="books/book_citation_test/vol_1.pdf",
            storage_backend="local_disk"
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


if __name__ == "__main__":
    unittest.main()
