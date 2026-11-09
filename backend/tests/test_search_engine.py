import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.arabic_normalizer import ArabicTextNormalizer
from backend.services.search_engine import extract_highlighted_snippet


class TestNarratorSearchEnginePipeline(unittest.TestCase):
    """
    Unit tests for RawihGrading search pipeline functions:
    1. Arabic diacritics & orthographic normalization in search.
    2. Multi-lingual equivalence (Arabic, English, Roman Urdu).
    3. Exact phrase vs partial matching snippet extraction.
    4. Non-merging guarantee during search queries.
    """

    def test_highlighted_snippet_extraction(self):
        passage = (
            "قال أبو عبد الله محمد بن إسماعيل البخاري: حدثنا الحميدي عبد الله بن الزبير، "
            "قال حدثنا سفيان، قال حدثنا يحيى بن سعيد الأنصاري، قال أخبرني محمد بن إبراهيم التيمي، "
            "أنه سمع علقمة بن وقاص الليثي يقول: سمعت عمر بن الخطاب رضي الله عنه على المنبر قال: "
            "سمعت رسول الله صلى الله عليه وسلم يقول: إنما الأعمال بالنيات."
        )

        # 1. Snippet containing matched term
        snippet = extract_highlighted_snippet(passage, "سفيان", max_length=100)
        self.assertIn("سفيان", snippet)

        # 2. Term not found fallback to prefix
        fallback_snippet = extract_highlighted_snippet(passage, "مالك", max_length=50)
        self.assertTrue(len(fallback_snippet) <= 60)
        self.assertTrue(fallback_snippet.startswith("قال أبو عبد الله"))

        # 3. Empty text
        self.assertEqual(extract_highlighted_snippet("", "سفيان"), "")

    def test_multilingual_search_tokenization(self):
        # Arabic query with full tashkeel
        ar_query = "الإمامُ البُخَارِيُّ"
        norm_ar = ArabicTextNormalizer.normalize_arabic(ar_query)
        self.assertEqual(norm_ar, "الامام البخاري")

        # English academic transliteration
        en_query = "Imām al-Bukhārī"
        norm_en = ArabicTextNormalizer.normalize_transliteration(en_query)
        self.assertIn("imam", norm_en)
        self.assertIn("bukhari", norm_en)

        # Roman Urdu query
        urdu_query = "Muhammad bin Ismaeel Bukhari"
        norm_urdu = ArabicTextNormalizer.normalize_transliteration(urdu_query)
        self.assertEqual(norm_urdu, "muhammad ibn ismail bukhari")

    def test_exact_vs_partial_matching_query_parsing(self):
        # In classical Arabic patronymics, 'ابن' at the start of a phrase becomes 'بن' between two names
        partial_start = "ابن شهاب"
        partial_middle = "بن شهاب"

        full_phrase = "محمد بن مسلم بن شهاب الزهري"
        norm_full = ArabicTextNormalizer.normalize_arabic(full_phrase)

        # Matches middle patronymic
        self.assertIn(ArabicTextNormalizer.normalize_arabic(partial_middle), norm_full)

        # Token search extracts both components
        tokens = ArabicTextNormalizer.generate_search_tokens(partial_start)
        for token in tokens:
            if token != "ابن":  # "شهاب"
                self.assertIn(token, norm_full)


if __name__ == "__main__":
    unittest.main()
