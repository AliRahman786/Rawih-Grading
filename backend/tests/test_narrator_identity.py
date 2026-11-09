import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.arabic_normalizer import ArabicTextNormalizer


class TestNarratorIdentityMatching(unittest.TestCase):
    """
    Unit test suite verifying narrator identity, alias matching, and multi-lingual query handling:
    1. Arabic (vocalized & unvocalized)
    2. English academic transliteration
    3. Roman Urdu variants (e.g. 'Muhammad bin Ismail', 'Usman', 'Mohammad')
    4. Non-merging of distinct narrators
    """

    def test_bukhari_multilingual_queries(self):
        """
        Tests the prompt's explicit requirement:
        - محمد بن إسماعيل
        - Muhammad ibn Ismail
        - Muhammad bin Ismail
        Must all normalize to matching search tokens.
        """
        # Canonical Arabic vocalized
        ar_vocalized = "مُحَمَّدُ بْنُ إِسْمَاعِيلَ الْبُخَارِيُّ"
        norm_ar = ArabicTextNormalizer.normalize_arabic(ar_vocalized)
        self.assertEqual(norm_ar, "محمد بن اسماعيل البخاري")

        # English transliteration
        en_query = "Muhammad ibn Ismail"
        norm_en = ArabicTextNormalizer.normalize_transliteration(en_query)
        self.assertEqual(norm_en, "muhammad ibn ismail")

        # Roman Urdu variant (bin instead of ibn)
        urdu_query = "Muhammad bin Ismail"
        norm_urdu = ArabicTextNormalizer.normalize_transliteration(urdu_query)
        self.assertEqual(norm_urdu, "muhammad ibn ismail")

        # Both English and Roman Urdu yield the exact identical normalized search key
        self.assertEqual(norm_en, norm_urdu)

    def test_roman_urdu_phonetic_variations(self):
        """
        Verifies common subcontinent / Roman Urdu spelling conventions:
        - 'Mohammed' / 'Mohamad' -> 'muhammad'
        - 'Usman' -> 'uthman'
        - 'Ismaeel' -> 'ismail'
        """
        self.assertEqual(
            ArabicTextNormalizer.normalize_transliteration("Mohammed bin Ismaeel"),
            "muhammad ibn ismail"
        )
        self.assertEqual(
            ArabicTextNormalizer.normalize_transliteration("Usman bin Affan"),
            "uthman ibn affan"
        )
        self.assertEqual(
            ArabicTextNormalizer.normalize_transliteration("Uthman ibn Affan"),
            "uthman ibn affan"
        )

    def test_kunya_and_nasab_token_search(self):
        """
        Verifies tokenization for searching via Kunya (e.g. أبو عبد الله) or Nasab.
        """
        tokens = ArabicTextNormalizer.generate_search_tokens("أَبُو عَبْدِ اللَّهِ")
        self.assertEqual(tokens, ["ابو", "عبد", "الله"])

        tokens_en = ArabicTextNormalizer.generate_search_tokens("Abu Abd Allah")
        self.assertEqual(tokens_en, ["abu", "abd", "allah"])

    def test_separate_narrators_retained(self):
        """
        Ensures distinct narrators with overlapping names are never merged:
        - Muhammad ibn Ismail al-Bukhari (Imam Bukhari)
        - Muhammad ibn Ismail al-Salami
        - Ismail ibn Muhammad
        """
        n1 = ArabicTextNormalizer.normalize_arabic("مُحَمَّدُ بْنُ إِسْمَاعِيلَ الْبُخَارِيُّ")
        n2 = ArabicTextNormalizer.normalize_arabic("مُحَمَّدُ بْنُ إِسْمَاعِيلَ السُّلَمِيُّ")
        n3 = ArabicTextNormalizer.normalize_arabic("إِسْمَاعِيلُ بْنُ مُحَمَّدٍ")

        self.assertNotEqual(n1, n2)
        self.assertNotEqual(n1, n3)
        self.assertNotEqual(n2, n3)


if __name__ == "__main__":
    unittest.main()
