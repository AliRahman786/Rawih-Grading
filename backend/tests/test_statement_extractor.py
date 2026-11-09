import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.statement_extractor import ScholarlyStatementExtractionService


class TestScholarlyStatementExtractor(unittest.TestCase):
    """
    Unit tests for scholarly statement extraction:
    1. Direct scholarly statement detection.
    2. Quoted scholar attribution (e.g. Ibn Ma'in, Abu Hatim).
    3. Editorial commentary identification.
    4. Uncertain attribution (passive voice 'قيل').
    5. Keyword contextual disambiguation (rejecting false positives).
    """

    def test_direct_statement_extraction(self):
        # Author directly assesses the narrator
        text = "قلت: هو ثقة ثبت إمام في الحديث، احتج به الجماعة."
        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(
            page_text=text,
            book_author_arabic="ابن حجر",
            book_author_english="Ibn Hajar"
        )
        self.assertEqual(len(drafts), 1)
        draft = drafts[0]
        self.assertEqual(draft.attribution_type, "DIRECT_STATEMENT")
        self.assertEqual(draft.scholar_name_arabic, "ابن حجر")
        self.assertEqual(draft.grade_term_arabic, "ثقة ثبت")
        self.assertEqual(draft.verdict_type, "TA'DIL")
        self.assertGreaterEqual(draft.confidence, 0.90)

    def test_quotation_attribution(self):
        # Author quotes Yahya ibn Ma'in
        text = "قال يحيى بن معين: صدوق لا بأس به، يكتب حديثه."
        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(
            page_text=text,
            book_author_arabic="المزي",
            book_author_english="Al-Mizzi"
        )
        self.assertEqual(len(drafts), 1)
        draft = drafts[0]
        self.assertEqual(draft.attribution_type, "QUOTATION")
        self.assertEqual(draft.scholar_name_arabic, "يحيى بن معين")
        self.assertEqual(draft.scholar_name_english, "Yahya ibn Ma'in")
        self.assertEqual(draft.verdict_type, "TA'DIL")
        self.assertIn("صدوق", draft.grade_term_arabic)

    def test_severe_jarh_quotation(self):
        # Quoted severe criticism from Al-Bukhari
        text = "وقال البخاري: منكر الحديث متروك، لا يحل الرواية عنه."
        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(text)
        self.assertEqual(len(drafts), 1)
        draft = drafts[0]
        self.assertEqual(draft.attribution_type, "QUOTATION")
        self.assertEqual(draft.scholar_name_arabic, "البخاري")
        self.assertEqual(draft.verdict_type, "JARH")
        self.assertEqual(draft.grade_term_arabic, "متروك الحديث")

    def test_editorial_commentary_detection(self):
        # Editor / Muhaqqiq note
        text = "قال المحقق: إسناده ضعيف جدا وفيه فلان متروك الحديث."
        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(text)
        self.assertEqual(len(drafts), 1)
        draft = drafts[0]
        self.assertEqual(draft.attribution_type, "EDITORIAL_COMMENTARY")
        self.assertEqual(draft.scholar_name_arabic, "المحقق")

    def test_uncertain_attribution_detection(self):
        # Passive / unverified attribution
        text = "وقيل: فيه لين ولا يحتج بحديثه."
        drafts = ScholarlyStatementExtractionService.extract_candidates_from_text(text)
        self.assertEqual(len(drafts), 1)
        draft = drafts[0]
        self.assertEqual(draft.attribution_type, "UNCERTAIN_ATTRIBUTION")
        self.assertIn("غير محدد", draft.scholar_name_arabic)

    def test_false_positive_rejection(self):
        # Keyword 'ثقة' appears, but refers to someone else (his father or teacher)
        father_text = "روى عن أبيه وكان أبوه ثقة عالما بالأخبار."
        drafts1 = ScholarlyStatementExtractionService.extract_candidates_from_text(father_text)
        self.assertEqual(len(drafts1), 0)

        third_party_text = "حدثنا رجل ثقة في البصرة عن قتادة."
        drafts2 = ScholarlyStatementExtractionService.extract_candidates_from_text(third_party_text)
        self.assertEqual(len(drafts2), 0)


if __name__ == "__main__":
    unittest.main()
