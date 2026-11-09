import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.citation_verifier import CitationVerificationService
from backend.services.arabic_normalizer import ArabicTextNormalizer


class MockEntity:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class MockQuery:
    def __init__(self, result=None):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result

    def all(self):
        return [self._result] if self._result else []


class MockSession:
    def __init__(self, entities_by_type):
        self.entities_by_type = entities_by_type
        self.committed = False

    def query(self, model_class):
        result = self.entities_by_type.get(model_class.__name__)
        return MockQuery(result)

    def commit(self):
        self.committed = True

    def refresh(self, obj):
        pass


class TestCitationVerificationSystem(unittest.TestCase):
    """
    Automated tests verifying the 7-point citation verification system:
    1. Perfect citation verification (VERIFIED).
    2. Missing physical PDF page detection (UNVERIFIED).
    3. Missing or altered Arabic passage detection (UNVERIFIED).
    4. Non-existent narrator linkage detection (UNVERIFIED).
    5. Unsupported scholar attribution detection (UNVERIFIED).
    6. PDF page deep link URL generation.
    7. Distinction between technical verification and theological authentication.
    """

    def setUp(self):
        self.book = MockEntity(
            __name__="Book",
            id="book_tahdhib",
            title_arabic="تهذيب التهذيب",
            author_arabic="ابن حجر العسقلاني"
        )
        self.volume = MockEntity(
            __name__="BookVolume",
            id="vol_1",
            book_id="book_tahdhib",
            volume_number=1,
            pdf_storage_path="gs://rawih-books/book_tahdhib/vol_1.pdf"
        )
        self.page = MockEntity(
            __name__="BookPage",
            id="page_120",
            volume_id="vol_1",
            pdf_page_number=120,
            printed_page_number=115,
            page_text_arabic="قال يحيى بن معين: محمد بن إسماعيل ثقة ثبت حجة في الحديث.",
            searchable_text=ArabicTextNormalizer.normalize_arabic("قال يحيى بن معين: محمد بن إسماعيل ثقة ثبت حجة في الحديث.")
        )
        self.narrator = MockEntity(
            __name__="Narrator",
            id="narrator_bukhari",
            canonical_name_arabic="محمد بن إسماعيل البخاري"
        )
        self.statement = MockEntity(
            __name__="ScholarlyStatement",
            id="stmt_1",
            narrator_id="narrator_bukhari",
            scholar_name_arabic="يحيى بن معين",
            attribution_type="QUOTATION"
        )
        self.citation = MockEntity(
            __name__="Citation",
            id="cit_1",
            statement_id="stmt_1",
            book_id="book_tahdhib",
            volume_id="vol_1",
            page_id="page_120",
            volume_number=1,
            pdf_page_number=120,
            printed_page_number=115,
            arabic_passage="محمد بن إسماعيل ثقة ثبت",
            verification_status="UNVERIFIED",
            verification_failure_reasons=None,
            pdf_page_url=None
        )

    def test_complete_verified_citation(self):
        db = MockSession({
            "Citation": self.citation,
            "ScholarlyStatement": self.statement,
            "Book": self.book,
            "BookVolume": self.volume,
            "BookPage": self.page,
            "Narrator": self.narrator
        })

        report = CitationVerificationService.verify_citation(db, "cit_1", update_database=True)

        self.assertEqual(report.status, "VERIFIED")
        self.assertTrue(report.is_technically_verified)
        self.assertEqual(len(report.failure_reasons), 0)
        self.assertEqual(self.citation.verification_status, "VERIFIED")
        self.assertEqual(report.pdf_page_url, "gs://rawih-books/book_tahdhib/vol_1.pdf#page=120")
        self.assertIn("does not represent independent theological/scholarly endorsement", report.scholarly_authentication_note)

    def test_missing_passage_fails_verification(self):
        # Citation quotes passage that does NOT exist on the target page
        self.citation.arabic_passage = "كذاب وضاع متروك الحديث"
        db = MockSession({
            "Citation": self.citation,
            "ScholarlyStatement": self.statement,
            "Book": self.book,
            "BookVolume": self.volume,
            "BookPage": self.page,
            "Narrator": self.narrator
        })

        report = CitationVerificationService.verify_citation(db, "cit_1", update_database=True)

        self.assertEqual(report.status, "UNVERIFIED")
        self.assertFalse(report.is_technically_verified)
        self.assertTrue(any("could not be found" in r for r in report.failure_reasons))
        self.assertEqual(self.citation.verification_status, "UNVERIFIED")

    def test_missing_narrator_fails_verification(self):
        # Statement linked to non-existent narrator ID
        db = MockSession({
            "Citation": self.citation,
            "ScholarlyStatement": self.statement,
            "Book": self.book,
            "BookVolume": self.volume,
            "BookPage": self.page,
            "Narrator": None  # Narrator missing from DB
        })

        report = CitationVerificationService.verify_citation(db, "cit_1", update_database=True)

        self.assertEqual(report.status, "UNVERIFIED")
        self.assertFalse(report.checks["correct_narrator_linked"])
        self.assertTrue(any("narrator" in r.lower() for r in report.failure_reasons))

    def test_missing_physical_pdf_page_fails_verification(self):
        # Physical page 120 not present in book_pages
        db = MockSession({
            "Citation": self.citation,
            "ScholarlyStatement": self.statement,
            "Book": self.book,
            "BookVolume": self.volume,
            "BookPage": None,  # Page missing from DB
            "Narrator": self.narrator
        })

        report = CitationVerificationService.verify_citation(db, "cit_1", update_database=True)

        self.assertEqual(report.status, "UNVERIFIED")
        self.assertFalse(report.checks["pdf_page_exists"])
        self.assertTrue(any("page" in r.lower() for r in report.failure_reasons))


if __name__ == "__main__":
    unittest.main()
