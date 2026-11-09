import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.indexing_pipeline import (
    BookIndexingPipeline,
    normalize_arabic_search_text,
)


class TestIndexingPipeline(unittest.TestCase):
    def test_arabic_search_normalization(self):
        # 1. Tashkeel / Harakat stripping
        vocalized = "ثِقَةٌ ثَبْتٌ إِمَامٌ حُجَّةٌ"
        normalized = normalize_arabic_search_text(vocalized)
        self.assertEqual(normalized, "ثقه ثبت امام حجه")

        # 2. Alef normalization (أ, إ, آ -> ا)
        alef_variants = "أحمد إبراهيم آدم"
        self.assertEqual(normalize_arabic_search_text(alef_variants), "احمد ابراهيم ادم")

        # 3. Ta Marbutah and Ya normalization (ة -> ه, ى -> ي)
        variants = "المدينة المنورة وموسى وعيسى"
        self.assertEqual(normalize_arabic_search_text(variants), "المدينه المنوره وموسي وعيسي")

        # 4. Tatweel / Kashida removal
        tatweel_text = "مـــحـــمـــد"
        self.assertEqual(normalize_arabic_search_text(tatweel_text), "محمد")

        # 5. Empty / whitespace handling
        self.assertEqual(normalize_arabic_search_text("   "), "")
        self.assertEqual(normalize_arabic_search_text(None), "")


if __name__ == "__main__":
    unittest.main()
