import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.api.fastapi_compat import HTTPException
from backend.api.rate_limiter import SlidingWindowRateLimiter
from backend.api.v1.endpoints.auth import _hash_pw, _verify_pw, get_current_user, require_admin
from backend.api.v1.endpoints.health import get_health, get_readiness
from backend.schemas.user import UserProfileResponse
from backend.services.arabic_normalizer import ArabicTextNormalizer
from backend.services.citation_verifier import CitationVerificationService
from backend.services.gemini_service import GeminiIntegrationService
from backend.services.pdf_validator import PdfValidationService
from backend.services.search_engine import NarratorSearchEngine
from backend.services.statement_extractor import ScholarlyStatementExtractionService
from backend.services.storage_service import StorageService
from backend.tests.sample_pdf_factory import create_minimal_pdf_bytes as build_synthetic_pdf


class AuditMockEntity:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class AuditMockQuery:
    def __init__(self, items):
        self._items = items if isinstance(items, list) else ([items] if items is not None else [])

    def options(self, *args, **kwargs):
        return self

    def join(self, *args, **kwargs):
        return self

    def outerjoin(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def offset(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def count(self):
        return len(self._items)

    def first(self):
        return self._items[0] if self._items else None

    def all(self):
        return list(self._items)


class AuditMockSession:
    def __init__(self, store):
        self.store = store
        self.committed = False

    def query(self, *model_classes):
        primary_cls = model_classes[0] if model_classes else None
        name = getattr(primary_cls, "__name__", str(primary_cls))
        return AuditMockQuery(self.store.get(name, []))

    def commit(self):
        self.committed = True

    def refresh(self, obj):
        pass


class TestProductionReadinessAudit(unittest.TestCase):
    """
    Production-Readiness Audit Test Suite covering all mandatory test scenarios
    plus authentication, RBAC, Gemini BYOK encryption & user isolation, storage,
    and Cloud Run readiness probes.
    """

    def setUp(self):
        GeminiIntegrationService._sessions.clear()
        GeminiIntegrationService._mock_transport = None

    def tearDown(self):
        GeminiIntegrationService._sessions.clear()
        GeminiIntegrationService._mock_transport = None

    def test_1_search_without_gemini(self):
        """
        1. Search without Gemini:
        Verifies narrator search works with zero Gemini API key configured and never
        generates AI conclusions.
        """
        status = GeminiIntegrationService.get_status("audit_user_no_ai")
        self.assertFalse(status.is_connected)

        narrator = AuditMockEntity(
            __name__="Narrator",
            id="n_zuhri",
            canonical_name_arabic="محمد بن مسلم بن شهاب الزهري",
            canonical_name_english="Muhammad ibn Muslim al-Zuhri",
            normalized_search_name=ArabicTextNormalizer.normalize_arabic("محمد بن مسلم بن شهاب الزهري"),
            normalized_search_translit="muhammad ibn muslim al zuhri",
            kunya_arabic="أبو بكر",
            kunya_english="Abu Bakr",
            laqab_arabic="الزهري",
            nasab_arabic="القرشي الزهري",
            tabaqah="الطبقة الرابعة",
            birth_year_hijri=58,
            death_year_hijri=124,
            places_of_stay="المدينة",
            biography_summary="إمام أهل الحجاز",
            aliases=[]
        )
        db = AuditMockSession({"Narrator": [narrator], "BookPage": [], "Citation": []})
        res = NarratorSearchEngine.execute_search(db=db, query="الزهري")
        self.assertEqual(res.query, "الزهري")
        self.assertGreaterEqual(len(res.results), 1)
        self.assertEqual(res.results[0].narrator.id, "n_zuhri")

    def test_2_search_and_translation_with_gemini_byok_isolation_and_encryption(self):
        """
        2. Search with Gemini BYOK:
        Verifies BYOK key encryption at rest, prohibition of shared 'default' session,
        strict per-user isolation, and passage-grounded translation.
        """
        # Shared 'default' session must be rejected
        with self.assertRaises(ValueError):
            GeminiIntegrationService.connect("AIzaSyDefaultForbidden", session_id="default")

        session_a = "user_researcher_a"
        session_b = "user_researcher_b"
        raw_key = "AIzaSyAuditValidKey1234567890"
        GeminiIntegrationService.connect(raw_key, model_name="gemini-2.5-flash", session_id=session_a)

        # Verify key is encrypted in memory (never stored in raw plaintext)
        sess_obj = GeminiIntegrationService.get_session(session_a)
        self.assertIsNotNone(sess_obj._encrypted_api_key)
        self.assertNotIn(raw_key, sess_obj._encrypted_api_key)
        self.assertEqual(sess_obj.api_key, raw_key)

        # Verify User B has zero access to User A's key
        status_b = GeminiIntegrationService.get_status(session_id=session_b)
        self.assertFalse(status_b.is_connected)
        self.assertIsNone(status_b.masked_key)

        from backend.schemas.gemini import GeminiVerifyResponse
        def mock_caller(op, key, model, **kwargs):
            if op == "verify":
                return GeminiVerifyResponse(success=True, status="VERIFIED", message="Connection verified.", model_used=model, latency_ms=45)
            elif op == "translation_english":
                return "He is trustworthy, solid, and authoritative in Hadith."
            return None

        GeminiIntegrationService._mock_transport = mock_caller
        verify_res = GeminiIntegrationService.verify_connection(session_id=session_a)
        self.assertTrue(verify_res.success)
        self.assertEqual(verify_res.status, "VERIFIED")

        trans_res = GeminiIntegrationService.translate_to_english(
            arabic_text="قال يحيى بن معين: ثقة ثبت حجة.",
            session_id=session_a
        )
        self.assertEqual(trans_res.original_arabic, "قال يحيى بن معين: ثقة ثبت حجة.")
        self.assertTrue(len(trans_res.translated_text) > 0)
        self.assertIn("Does not constitute an independent Hadith verdict", trans_res.ai_boundary_disclaimer)

    def test_3_invalid_pdf_rejected(self):
        """
        3. Invalid PDF:
        Verifies non-PDF files and image-only PDFs without extractable Arabic text are rejected.
        """
        corrupt_bytes = b"NOT_A_PDF_HEADER_DATA_STREAM_1234567890" * 5
        report, pages = PdfValidationService.validate_and_extract(corrupt_bytes, "corrupt.pdf")
        self.assertEqual(report.status, "REJECTED")
        self.assertEqual(len(pages), 0)

        image_only_pdf = build_synthetic_pdf(["", ""])
        img_report, _ = PdfValidationService.validate_and_extract(image_only_pdf, "scanned.pdf")
        self.assertEqual(img_report.status, "REJECTED")

    def test_4_duplicate_pdf_detection_and_storage_service(self):
        """
        4. Duplicate PDF & Storage Service:
        Verifies identical PDF uploads produce identical SHA-256 hashes and StorageService
        uploads, verifies checksums, reads bytes, and deletes volumes cleanly.
        """
        arabic_page = "حدثنا محمد بن مسلم الزهري عن أنس بن مالك قال رسول الله صلى الله عليه وسلم"
        pdf_a = build_synthetic_pdf([arabic_page])
        pdf_b = build_synthetic_pdf([arabic_page])

        rep_a, _ = PdfValidationService.validate_and_extract(pdf_a, "vol1_a.pdf")
        rep_b, _ = PdfValidationService.validate_and_extract(pdf_b, "vol1_b.pdf")
        self.assertEqual(rep_a.sha256_hash, rep_b.sha256_hash)

        stored = StorageService.upload_pdf_volume(
            book_id="b_test_store",
            volume_number=1,
            pdf_bytes=pdf_a,
            original_filename="../unsafe_path/tahdhib vol 1.pdf"
        )
        self.assertEqual(stored.sha256_checksum, rep_a.sha256_hash)
        self.assertNotIn("..", stored.sanitized_filename)
        self.assertTrue(StorageService.verify_stored_object("b_test_store", 1, expected_sha256=rep_a.sha256_hash))
        self.assertEqual(StorageService.read_pdf_bytes("b_test_store", 1), pdf_a)
        self.assertTrue(StorageService.delete_pdf_volume("b_test_store", 1))
        self.assertFalse(StorageService.verify_stored_object("b_test_store", 1))

    def test_5_incorrect_arabic_encoding_detected(self):
        """
        5. Incorrect Arabic encoding:
        Verifies PDF streams containing invalid UTF-8 / replacement characters or null bytes
        are flagged with has_suspicious_encoding=True and pages_with_encoding_issues > 0.
        """
        corrupt_arabic_text = "قال أحمد بن حنبل: \ufffd\ufffd ثقة ثبت \x00 في الحديث"
        pdf_bytes = build_synthetic_pdf([corrupt_arabic_text])
        report, _ = PdfValidationService.validate_and_extract(pdf_bytes, "bad_encoding.pdf")

        self.assertGreater(report.pages_with_encoding_issues, 0)
        self.assertTrue(report.page_details[0].has_suspicious_encoding)

    def test_6_missing_and_mismatched_printed_page_handling(self):
        """
        6. Missing printed page:
        Verifies:
        - When printed page is missing on both citation and book page, printed_page_recorded is False
          while physical PDF page still anchors the citation.
        - When printed page is present on book page (e.g., 115) and citation has a conflicting number (999),
          verification fails with UNVERIFIED.
        """
        book = AuditMockEntity(__name__="Book", id="b1", title_arabic="تهذيب التهذيب", author_arabic="ابن حجر")
        vol = AuditMockEntity(__name__="BookVolume", id="v1", book_id="b1", volume_number=1, pdf_storage_path="gs://b1/v1.pdf")
        page_no_printed = AuditMockEntity(
            __name__="BookPage",
            id="p1",
            volume_id="v1",
            pdf_page_number=50,
            printed_page_number=None,
            page_text_arabic="قال ابن حجر: محمد بن مسلم ثقة ثبت.",
            searchable_text=ArabicTextNormalizer.normalize_arabic("قال ابن حجر: محمد بن مسلم ثقة ثبت.")
        )
        narrator = AuditMockEntity(__name__="Narrator", id="n1", canonical_name_arabic="محمد بن مسلم")
        stmt = AuditMockEntity(
            __name__="ScholarlyStatement",
            id="s1",
            narrator_id="n1",
            scholar_name_arabic="ابن حجر",
            attribution_type="DIRECT_STATEMENT"
        )
        cit = AuditMockEntity(
            __name__="Citation",
            id="c1",
            statement_id="s1",
            book_id="b1",
            volume_id="v1",
            page_id="p1",
            volume_number=1,
            pdf_page_number=50,
            printed_page_number=None,
            arabic_passage="محمد بن مسلم ثقة ثبت",
            verification_status="UNVERIFIED",
            verification_failure_reasons=None,
            pdf_page_url=None
        )
        db = AuditMockSession({
            "Citation": cit,
            "ScholarlyStatement": stmt,
            "Book": book,
            "BookVolume": vol,
            "BookPage": page_no_printed,
            "Narrator": narrator
        })
        rep = CitationVerificationService.verify_citation(db, "c1")
        self.assertFalse(rep.checks["printed_page_recorded"])
        self.assertTrue(rep.checks["pdf_page_exists"])
        self.assertEqual(rep.status, "VERIFIED")

        # Now test conflicting printed page number -> must mark UNVERIFIED
        page_with_printed = AuditMockEntity(
            __name__="BookPage",
            id="p1",
            volume_id="v1",
            pdf_page_number=50,
            printed_page_number=115,
            page_text_arabic="قال ابن حجر: محمد بن مسلم ثقة ثبت.",
            searchable_text=ArabicTextNormalizer.normalize_arabic("قال ابن حجر: محمد بن مسلم ثقة ثبت.")
        )
        cit.printed_page_number = 999  # Mismatched printed page
        db_conflict = AuditMockSession({
            "Citation": cit,
            "ScholarlyStatement": stmt,
            "Book": book,
            "BookVolume": vol,
            "BookPage": page_with_printed,
            "Narrator": narrator
        })
        rep_conflict = CitationVerificationService.verify_citation(db_conflict, "c1")
        self.assertFalse(rep_conflict.checks["printed_page_recorded"])
        self.assertEqual(rep_conflict.status, "UNVERIFIED")

    def test_7_unverified_scholarly_quotation_and_unsupported_scholar(self):
        """
        7. Unverified scholarly quotation:
        Verifies that if a quotation or scholar attribution is not found in the source page,
        the citation is strictly marked UNVERIFIED.
        """
        book = AuditMockEntity(__name__="Book", id="b1", title_arabic="تهذيب التهذيب", author_arabic="ابن حجر")
        vol = AuditMockEntity(__name__="BookVolume", id="v1", book_id="b1", volume_number=1, pdf_storage_path="gs://b1/v1.pdf")
        page = AuditMockEntity(
            __name__="BookPage",
            id="p1",
            volume_id="v1",
            pdf_page_number=50,
            printed_page_number=45,
            page_text_arabic="قال يحيى بن معين: هو ثقة في الحديث.",
            searchable_text=ArabicTextNormalizer.normalize_arabic("قال يحيى بن معين: هو ثقة في الحديث.")
        )
        narrator = AuditMockEntity(__name__="Narrator", id="n1", canonical_name_arabic="فلان")
        stmt = AuditMockEntity(
            __name__="ScholarlyStatement",
            id="s1",
            narrator_id="n1",
            scholar_name_arabic="البخاري",
            attribution_type="QUOTATION"
        )
        cit = AuditMockEntity(
            __name__="Citation",
            id="c1",
            statement_id="s1",
            book_id="b1",
            volume_id="v1",
            page_id="p1",
            volume_number=1,
            pdf_page_number=50,
            printed_page_number=45,
            arabic_passage="هو ثقة في الحديث",
            verification_status="UNVERIFIED",
            verification_failure_reasons=None,
            pdf_page_url=None
        )
        db = AuditMockSession({
            "Citation": cit,
            "ScholarlyStatement": stmt,
            "Book": book,
            "BookVolume": vol,
            "BookPage": page,
            "Narrator": narrator
        })
        rep = CitationVerificationService.verify_citation(db, "c1")
        self.assertFalse(rep.checks["scholar_attribution_supported"])
        self.assertEqual(rep.status, "UNVERIFIED")

    def test_8_conflicting_scholarly_opinions_preserved(self):
        """
        8. Conflicting scholarly opinions:
        Verifies that when one critic praises a narrator (ثقة) and another criticizes him (ضعيف),
        both statements are extracted and preserved separately without calculating a single grade.
        """
        passage = (
            "قال يحيى بن معين: فلان بن علان ثقة لا بأس به. "
            "وقال أبو حاتم الرازي: هو ضعيف الحديث يخطئ كثيراً."
        )
        candidates = ScholarlyStatementExtractionService.extract_candidates_from_text(
            page_text=passage,
            book_author_arabic="المزي",
            book_author_english="Al-Mizzi"
        )
        self.assertGreaterEqual(len(candidates), 2)
        verdict_types = {c.verdict_type for c in candidates}
        self.assertIn("TA'DIL", verdict_types)
        self.assertIn("JARH", verdict_types)

    def test_9_security_auth_rbac_rate_limiting_and_health_probes(self):
        """
        Verifies random-salt PBKDF2 password hashing, unauthenticated request rejection (401),
        invalid Bearer token rejection (401), admin RBAC enforcement (403), sliding-window
        rate limiting (429), and Cloud Run /health and /ready probes.
        """
        h1 = _hash_pw("StrongResearcherPass!123")
        h2 = _hash_pw("StrongResearcherPass!123")
        self.assertTrue(h1.startswith("pbkdf2_sha256$"))
        self.assertNotEqual(h1, h2, "Each password hash must use a unique random salt")
        self.assertTrue(_verify_pw("StrongResearcherPass!123", h1))
        self.assertFalse(_verify_pw("WrongPassword", h1))

        # Missing Authorization header must raise 401
        with self.assertRaises(HTTPException) as ctx_missing:
            get_current_user(authorization=None)
        self.assertEqual(ctx_missing.exception.status_code, 401)

        # Invalid Bearer token must raise 401
        with self.assertRaises(HTTPException) as ctx:
            get_current_user(authorization="Bearer invalid_forged_token_xyz")
        self.assertEqual(ctx.exception.status_code, 401)

        # Non-admin user must be denied by require_admin (403)
        researcher_user = UserProfileResponse(
            id="u1",
            email="res@rawih.org",
            full_name="Researcher",
            role="researcher",
            is_active=True
        )
        with self.assertRaises(HTTPException) as ctx_admin:
            require_admin(current_user=researcher_user)
        self.assertEqual(ctx_admin.exception.status_code, 403)

        # Rate limiter must raise 429 after max_requests
        limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
        limiter.check_rate_limit("127.0.0.1")
        limiter.check_rate_limit("127.0.0.1")
        limiter.check_rate_limit("127.0.0.1")
        with self.assertRaises(HTTPException) as ctx_rl:
            limiter.check_rate_limit("127.0.0.1")
        self.assertEqual(ctx_rl.exception.status_code, 429)

        # Health and Readiness probes
        health = get_health()
        ready = get_readiness()
        self.assertIn(health.status, ("healthy", "degraded"))
        self.assertIn(ready.status, ("ready", "degraded_ready"))


if __name__ == "__main__":
    unittest.main()
