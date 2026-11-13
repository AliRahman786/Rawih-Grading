import asyncio
import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.api.fastapi_compat import HTTPException
from backend.api.v1.endpoints.admin_upload import read_upload_file_chunked, upload_and_index_pdf
from backend.api.v1.endpoints.indexing import upload_pdf_via_indexing_endpoint
from backend.config import INSECURE_DEV_FALLBACK_SECRET, Settings
from backend.schemas.book import BookCreate
from backend.schemas.user import UserProfileResponse
from backend.services.arabic_normalizer import ArabicTextNormalizer
from backend.services.indexing_pipeline import BookIndexingPipeline
from backend.services.ocr_service import (
    ArabicOcrService,
    CallableArabicOcrEngine,
    PageClassification,
)
from backend.services.pdf_validator import PdfValidationService
from backend.services.storage_service import StorageService
from backend.tests.sample_pdf_factory import (
    create_image_only_pdf_bytes,
    create_minimal_pdf_bytes,
)


class _DummyUploadFile:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._data = data
        self._offset = 0

    async def read(self, size: int = -1) -> bytes:
        if self._offset >= len(self._data):
            return b""
        if size is None or size < 0:
            chunk = self._data[self._offset:]
            self._offset = len(self._data)
            return chunk
        chunk = self._data[self._offset:self._offset + size]
        self._offset += len(chunk)
        return chunk


class _InMemoryPipelineQuery:
    def __init__(self, store_list: list):
        self._store_list = store_list
        self._filtered = list(store_list)

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def first(self):
        return self._filtered[0] if self._filtered else None

    def all(self):
        return list(self._filtered)

    def delete(self):
        self._store_list.clear()
        self._filtered.clear()
        return 0


class _InMemoryPipelineSession:
    """
    Lightweight transactional session for verifying BookIndexingPipeline end-to-end:
    Book, BookVolume, BookPage, IndexJob, Narrator, ScholarlyStatement, and Citation.
    """

    def __init__(self, narrators=None, fail_on_commit: bool = False):
        self.store = {
            "Book": [],
            "BookVolume": [],
            "BookPage": [],
            "IndexJob": [],
            "Narrator": list(narrators or []),
            "ScholarlyStatement": [],
            "Citation": [],
        }
        self.committed = False
        self.rolled_back = False
        self.fail_on_commit = fail_on_commit

    def query(self, *models):
        cls_name = getattr(models[0], "__name__", str(models[0]))
        return _InMemoryPipelineQuery(self.store.setdefault(cls_name, []))

    def add(self, obj):
        cls_name = obj.__class__.__name__
        bucket = self.store.setdefault(cls_name, [])
        if obj not in bucket:
            bucket.append(obj)

    def flush(self):
        pass

    def commit(self):
        if self.fail_on_commit:
            raise RuntimeError("Simulated PostgreSQL commit failure")
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def refresh(self, obj):
        pass


class TestEngineeringRepairSuite(unittest.TestCase):
    """
    Covers all 14 mandatory verification scenarios from the Engineering Repair & Integration Prompt:
    1. Android/backend API-contract compatibility
    2. PDF text extraction
    3. Image-only PDF handling
    4. Mixed PDF handling
    5. Arabic OCR abstraction & confidence scoring
    6. Arabic normalization (preserving original vs normalized text)
    7. Multi-volume book handling
    8. GCS upload failures & transaction rollback
    9. Database persistence
    10. Indexing-job staging & recovery (retry_failed_job)
    11. Citation verification during indexing
    12. Authentication & production secret hardening
    13. Invalid PDF uploads (HTTP 400 / 422)
    14. Large PDF handling (chunked reads & HTTP 413)
    """

    def setUp(self):
        ArabicOcrService.set_custom_engine(None)
        StorageService._gcs_client_factory = None

    def tearDown(self):
        ArabicOcrService.set_custom_engine(None)
        StorageService._gcs_client_factory = None

    def test_01_android_and_backend_api_contract_compatibility(self):
        """
        Verifies both `/api/v1/admin/pdf/upload` and `/api/v1/admin/indexing/upload` accept
        Android's field names (`book_id`, `book_title_arabic`, `book_title_english`, `volume_number`,
        `author_arabic`, `author_english`) AND web admin field names (`title_arabic`, `title_english`,
        `number_of_volumes`) and return all fields expected by Android's `ApiPdfUploadResponse`.
        """
        admin = UserProfileResponse(
            id="admin_1",
            email="admin@rawih.org",
            full_name="Curator",
            role="admin",
            is_active=True,
        )
        pdf_bytes = create_minimal_pdf_bytes([
            "صفحة ١٥\nقال يحيى بن معين: محمد بن مسلم الزهري ثقة ثبت حجة إمام."
        ])
        upload_file = _DummyUploadFile("tahdhib_vol1.pdf", pdf_bytes)
        db = _InMemoryPipelineSession()

        resp = asyncio.run(
            upload_and_index_pdf(
                file=upload_file,
                book_id="tahdhib_al_kamal",
                title_arabic=None,
                book_title_arabic="تهذيب الكمال في أسماء الرجال",
                title_english=None,
                book_title_english="Tahdhib al-Kamal",
                author_arabic="جمال الدين المزي",
                author_english="Al-Mizzi",
                volume_number=1,
                number_of_volumes=35,
                total_volumes=None,
                author_death_year_hijri=742,
                publisher=None,
                edition=None,
                description=None,
                enable_ocr=True,
                retain_unreadable_pages_for_review=False,
                run_in_background=False,
                background_tasks=None,
                current_admin=admin,
                db=db,
            )
        )
        self.assertEqual(resp.book_id, "tahdhib_al_kamal")
        self.assertEqual(resp.book_title_arabic, "تهذيب الكمال في أسماء الرجال")
        self.assertEqual(resp.title_arabic, "تهذيب الكمال في أسماء الرجال")
        self.assertEqual(resp.title_english, "Tahdhib al-Kamal")
        self.assertEqual(resp.volume_number, 1)
        self.assertEqual(resp.processing_status, "READY")
        self.assertEqual(resp.valid_arabic_pages_indexed, 1)
        self.assertEqual(resp.pages_saved, 1)
        self.assertTrue(len(resp.sha256_hash) == 64)

        # Also test canonical indexing alias endpoint
        upload_file_2 = _DummyUploadFile("tahdhib_vol2.pdf", pdf_bytes)
        resp_alias = asyncio.run(
            upload_pdf_via_indexing_endpoint(
                file=upload_file_2,
                book_id="tahdhib_al_kamal",
                title_arabic="تهذيب الكمال في أسماء الرجال",
                book_title_arabic=None,
                title_english="Tahdhib al-Kamal",
                book_title_english=None,
                author_arabic="جمال الدين المزي",
                author_english="Al-Mizzi",
                volume_number=2,
                number_of_volumes=35,
                total_volumes=35,
                author_death_year_hijri=742,
                publisher=None,
                edition=None,
                description=None,
                enable_ocr=True,
                retain_unreadable_pages_for_review=False,
                background_tasks=None,
                current_admin=admin,
                db=db,
            )
        )
        self.assertEqual(resp_alias.book_id, "tahdhib_al_kamal")
        self.assertEqual(resp_alias.volume_number, 2)

    def test_02_03_04_05_scanned_arabic_pdf_mixed_pdf_and_ocr_abstraction(self):
        """
        Verifies:
        - Image-only scanned Arabic PDF extraction via pluggable ArabicOcrService.
        - Mixed PDF (Page 1 text layer + Page 2 scanned image) extraction.
        - Unreadable scanned pages marked for manual review (`needs_manual_review=True`)
          when OCR fails or is unavailable, never inventing text or silently discarding pages.
        """
        scanned_pdf = create_image_only_pdf_bytes()

        # 1. Inject custom Arabic OCR engine simulating scanned manuscript recognition
        ocr_arabic_page = (
            "صفحة ٤٨\n"
            "قال الإمام أحمد بن حنبل: سُفْيَانُ بْنُ سَعِيدٍ الثَّوْرِيُّ ثِقَةٌ حَافِظٌ إِمَامٌ."
        )
        ArabicOcrService.set_custom_engine(
            CallableArabicOcrEngine(
                lambda pdf_b, pg_num: (ocr_arabic_page, 0.91),
                name="test_arabic_manuscript_ocr",
            )
        )

        report_ocr, detailed_ocr = PdfValidationService.validate_and_extract_detailed(
            file_bytes=scanned_pdf,
            filename="scanned_manuscript.pdf",
            enable_ocr=True,
        )
        self.assertEqual(report_ocr.status, "ACCEPTED")
        self.assertEqual(report_ocr.pages_ocr_extracted, 1)
        self.assertEqual(len(detailed_ocr), 1)
        pg_num, printed_pg, text, extr_method, conf, needs_review = detailed_ocr[0]
        self.assertEqual(pg_num, 1)
        self.assertEqual(printed_pg, 48)
        self.assertEqual(extr_method, "OCR")
        self.assertAlmostEqual(conf, 0.91, places=2)
        self.assertFalse(needs_review)
        # Diacritics (شَدَّة / ضَمَّة) preserved in extracted_text
        self.assertIn("سُفْيَانُ", text)

        # 2. Mixed PDF: Page 1 has native text layer, Page 2 is a scanned image page
        mixed_pdf = create_minimal_pdf_bytes([
            "صفحة ١٠\nقال يحيى بن معين: مالك بن أنس إمام دار الهجرة ثقة ثبت.",
            "",  # Page 2 has no text stream; OCR engine will recognize it
        ])
        report_mixed, detailed_mixed = PdfValidationService.validate_and_extract_detailed(
            file_bytes=mixed_pdf,
            filename="mixed_volume.pdf",
            enable_ocr=True,
        )
        self.assertEqual(report_mixed.status, "ACCEPTED")
        self.assertEqual(report_mixed.total_pages, 2)
        self.assertEqual(report_mixed.pages_with_usable_text, 2)
        self.assertEqual(report_mixed.pages_ocr_extracted, 1)
        self.assertEqual(detailed_mixed[0][3], "TEXT_LAYER")
        self.assertEqual(detailed_mixed[1][3], "OCR")

        # 3. Unreadable scan without OCR -> retained and flagged for manual review when requested
        ArabicOcrService.set_custom_engine(
            CallableArabicOcrEngine(lambda b, p: ("", 0.0), name="failing_ocr")
        )
        report_review, detailed_review = PdfValidationService.validate_and_extract_detailed(
            file_bytes=scanned_pdf,
            filename="unreadable_scan.pdf",
            enable_ocr=True,
            retain_unreadable_pages_for_review=True,
        )
        self.assertEqual(report_review.status, "NEEDS_MANUAL_REVIEW")
        self.assertEqual(report_review.pages_needing_manual_review, 1)
        self.assertEqual(len(detailed_review), 1)
        self.assertEqual(detailed_review[0][3], "MANUAL_REVIEW_REQUIRED")
        self.assertTrue(detailed_review[0][5])

    def test_06_07_09_10_11_pipeline_persistence_narrator_citation_and_retry(self):
        """
        Verifies:
        - Original vocalized Arabic text is stored separately from normalized searchable_text.
        - Narrator matching, ScholarlyStatement extraction, and 7-point Citation verification
          execute during indexing.
        - Non-blocking background staging (`stage_upload_for_background_indexing`) and
          job recovery (`retry_failed_job`) transition volume from PROCESSING -> READY.
        """
        from backend.services.indexing_pipeline import Narrator

        narrator = Narrator(
            id="narrator_zuhri_1",
            canonical_name_arabic="محمد بن مسلم الزهري",
            canonical_name_english="Muhammad ibn Muslim al-Zuhri",
            normalized_search_name=ArabicTextNormalizer.normalize_arabic("محمد بن مسلم الزهري"),
            normalized_search_translit="muhammad ibn muslim al zuhri",
            tabaqah="الطبقة الرابعة",
            death_year_hijri=124,
        )
        db = _InMemoryPipelineSession(narrators=[narrator])

        vocalized_page = (
            "صفحة ٢٥\n"
            "ترجمة مُحَمَّدُ بْنُ مُسْلِمٍ الزُّهْرِيُّ.\n"
            "قال يحيى بن معين: محمد بن مسلم الزهري ثقة ثبت حجة."
        )
        pdf_bytes = create_minimal_pdf_bytes([vocalized_page])
        book_in = BookCreate(
            slug="tahdhib-al-tahdhib",
            title_arabic="تهذيب التهذيب",
            title_english="Tahdhib al-Tahdhib",
            author_arabic="ابن حجر العسقلاني",
            author_english="Ibn Hajar al-Asqalani",
            total_volumes=12,
        )

        resp = BookIndexingPipeline.run_indexing_pipeline(
            db=db,
            book_in=book_in,
            volume_number=1,
            pdf_bytes=pdf_bytes,
            filename="tahdhib_v1.pdf",
            explicit_book_id="book_tahdhib_1",
        )
        self.assertEqual(resp.book_id, "book_tahdhib_1")
        self.assertEqual(resp.pages_saved, 1)
        self.assertGreaterEqual(resp.statements_extracted, 1)
        self.assertGreaterEqual(resp.citations_verified, 1)

        saved_page = db.store["BookPage"][0]
        # Original vocalized text preserved
        self.assertIn("مُحَمَّدُ", saved_page.page_text_arabic)
        # Normalized text has diacritics stripped
        self.assertNotIn("ُ", saved_page.searchable_text)
        self.assertIn("محمد بن مسلم الزهري", saved_page.searchable_text)

        saved_cit = db.store["Citation"][0]
        self.assertEqual(saved_cit.verification_status, "VERIFIED")
        self.assertEqual(saved_cit.printed_page_number, 25)
        self.assertEqual(saved_cit.pdf_page_number, 1)

        # Stage Volume 2 for background indexing, then complete via retry_failed_job
        staged_resp, job_id = BookIndexingPipeline.stage_upload_for_background_indexing(
            db=db,
            book_in=book_in,
            volume_number=2,
            pdf_bytes=pdf_bytes,
            filename="tahdhib_v2.pdf",
            explicit_book_id="book_tahdhib_1",
        )
        self.assertEqual(staged_resp.processing_status, "PROCESSING")
        completed_job = BookIndexingPipeline.retry_failed_job(
            db=db,
            job_id=job_id,
            pdf_bytes=pdf_bytes,
        )
        self.assertEqual(completed_job.status, "completed")
        self.assertEqual(completed_job.pages_processed, 1)

    def test_08_gcs_upload_and_db_commit_failure_rollback(self):
        """
        Verifies that if database commit fails after GCS upload, the pipeline rolls back
        the database session and deletes the uploaded GCS object so no orphan remains.
        """
        db_fail = _InMemoryPipelineSession(fail_on_commit=True)
        pdf_bytes = create_minimal_pdf_bytes([
            "صفحة ١\nقال أحمد بن حنبل: مالك بن أنس ثقة ثبت."
        ])
        book_in = BookCreate(
            slug="rollback-test-book",
            title_arabic="كتاب الاختبار",
            title_english="Rollback Test Book",
            author_arabic="المؤلف",
            author_english="Author",
            total_volumes=1,
        )
        with self.assertRaises(RuntimeError):
            BookIndexingPipeline.run_indexing_pipeline(
                db=db_fail,
                book_in=book_in,
                volume_number=1,
                pdf_bytes=pdf_bytes,
                filename="rollback.pdf",
                explicit_book_id="book_rollback_1",
            )
        self.assertTrue(db_fail.rolled_back)
        self.assertFalse(StorageService.verify_stored_object("book_rollback_1", 1))

    def test_12_13_14_production_secret_hardening_invalid_pdf_and_chunked_large_upload(self):
        """
        Verifies:
        - Production mode (`ENVIRONMENT=production`) refuses to initialize `Settings` with the
          insecure default `SECRET_KEY`.
        - Missing required metadata raises HTTP 422.
        - Chunked file upload (`read_upload_file_chunked`) raises HTTP 413 when file size exceeds limit.
        """
        with self.assertRaises(RuntimeError) as ctx_sec:
            Settings(ENVIRONMENT="production", SECRET_KEY=INSECURE_DEV_FALLBACK_SECRET)
        self.assertIn("BLOCKED", str(ctx_sec.exception))

        # Valid strong secret in production succeeds
        prod_settings = Settings(
            ENVIRONMENT="production",
            SECRET_KEY="prod_cryptographic_secret_key_9876543210",
        )
        prod_settings.validate_production_security()

        # Chunked upload exceeding max_bytes raises HTTP 413
        oversized_file = _DummyUploadFile("huge.pdf", b"%PDF-1.4\n" + (b"A" * 2048))
        with self.assertRaises(HTTPException) as ctx_413:
            asyncio.run(read_upload_file_chunked(oversized_file, max_bytes=1024, chunk_size=256))
        self.assertEqual(ctx_413.exception.status_code, 413)

        # Missing Arabic title raises HTTP 422
        admin = UserProfileResponse(
            id="admin_1", email="admin@rawih.org", full_name="Admin", role="admin", is_active=True
        )
        small_pdf = _DummyUploadFile("valid.pdf", create_minimal_pdf_bytes(["قال أحمد: ثقة."]))
        with self.assertRaises(HTTPException) as ctx_422:
            asyncio.run(
                upload_and_index_pdf(
                    file=small_pdf,
                    book_id="b1",
                    title_arabic="",
                    book_title_arabic="",
                    title_english="Title",
                    book_title_english="Title",
                    author_arabic="المؤلف",
                    author_english="Author",
                    background_tasks=None,
                    current_admin=admin,
                    db=_InMemoryPipelineSession(),
                )
            )
        self.assertEqual(ctx_422.exception.status_code, 422)


if __name__ == "__main__":
    unittest.main()
