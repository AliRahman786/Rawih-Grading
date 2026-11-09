import os
import sys
import unittest
sys.path.insert(0, os.path.abspath("."))

from backend.services.arabic_normalizer import ArabicTextNormalizer


class TestArabicTextNormalizer(unittest.TestCase):
    """
    Comprehensive test suite verifying Arabic text normalization for Islamic narrator names,
    confirming non-destructive two-representation architecture and distinct entity separation.
    """

    def test_strip_diacritics_and_harakat(self):
        """
        Verifies complete removal of Fathah, Dammah, Kasrah, Tanwin, Sukun, Shaddah, and Tatweel.
        """
        # Complex Hadith narrator name with full vocalization and shaddah
        vocalized = "مُحَمَّدُ بْنُ مُسْلِمِ بْنِ عُبَيْدِ اللَّهِ الزُّهْرِيُّ"
        result = ArabicTextNormalizer.strip_diacritics(vocalized)
        self.assertEqual(result, "محمد بن مسلم بن عبيد الله الزهري")

        # Tanwin and Sukun
        praise = "ثِقَةٌ ثَبْتٌ مَأْمُونٌ"
        self.assertEqual(ArabicTextNormalizer.strip_diacritics(praise), "ثقة ثبت مأمون")

        # Tatweel (Kashida)
        kashida = "الـــزُّهْـــرِيّ"
        self.assertEqual(ArabicTextNormalizer.strip_diacritics(kashida), "الزهري")

    def test_alef_variations(self):
        """
        Unifies all Alef forms (أ, إ, آ, ٱ) into a bare Alef (ا).
        """
        # Alef with Hamza above (أحمد) -> احمد
        self.assertEqual(ArabicTextNormalizer.normalize_alef_and_hamza("أحمد"), "احمد")

        # Alef with Hamza below (إسماعيل) -> اسماعيل
        self.assertEqual(ArabicTextNormalizer.normalize_alef_and_hamza("إسماعيل"), "اسماعيل")

        # Alef with Maddah (آدم) -> ادم
        self.assertEqual(ArabicTextNormalizer.normalize_alef_and_hamza("آدم"), "ادم")

        # Alef Wasla (ٱبن) -> ابن
        self.assertEqual(ArabicTextNormalizer.normalize_alef_and_hamza("ٱبن"), "ابن")

    def test_alif_maqsura_and_ta_marbutah(self):
        """
        Normalizes Alif Maqsura (ى -> ي) and Ta Marbutah (ة -> ه) for flexible keyword recall.
        """
        # Alif Maqsura: يحيى -> يحيي, موسى -> موسي, عيسى -> عيسي
        self.assertEqual(ArabicTextNormalizer.normalize_arabic("يَحْيَى"), "يحيي")
        self.assertEqual(ArabicTextNormalizer.normalize_arabic("مُوسَى"), "موسي")
        self.assertEqual(ArabicTextNormalizer.normalize_arabic("عِيسَى"), "عيسي")

        # Ta Marbutah: عروة -> عروه, قتادة -> قتاده, طلحة -> طلحه
        self.assertEqual(ArabicTextNormalizer.normalize_arabic("عُرْوَةُ بْنُ الزُّبَيْرِ"), "عروه بن الزبير")
        self.assertEqual(ArabicTextNormalizer.normalize_arabic("قَتَادَةُ بْنُ دِعَامَةَ"), "قتاده بن دعامه")

    def test_persian_and_eastern_arabic_variants(self):
        """
        Normalizes Persian/Urdu variants (ک -> ك, ی -> ي, ے -> ي, ہ -> ه).
        """
        # Persian Keheh (ک) -> Arabic Kaf (ك)
        persian_kaf = "مالک بن انس"
        self.assertEqual(ArabicTextNormalizer.normalize_arabic(persian_kaf), "مالك بن انس")

        # Farsi Yeh (ی U+06CC) -> Arabic Yeh (ي U+064A)
        farsi_yeh = "بخاری"
        self.assertEqual(ArabicTextNormalizer.normalize_arabic(farsi_yeh), "بخاري")

        # Urdu Yeh Barree (ے) -> ي
        urdu_yeh = "علے"
        self.assertEqual(ArabicTextNormalizer.normalize_arabic(urdu_yeh), "علي")

    def test_whitespace_and_punctuation_removal(self):
        """
        Cleans extra whitespace, Arabic commas (،), semicolons (؛), question marks (؟), brackets and quotes.
        """
        messy_text = "  «الإمام» :   مَالِكُ بْنُ أَنَسٍ ،   (الأصبحي) ؛   "
        expected = "الامام مالك بن انس الاصبحي"
        self.assertEqual(ArabicTextNormalizer.normalize_arabic(messy_text), expected)

    def test_transliteration_normalization(self):
        """
        Handles academic Latin transliterations with macrons and underdots.
        """
        # Mālik ibn Anas -> malik ibn anas
        self.assertEqual(ArabicTextNormalizer.normalize_transliteration("Mālik ibn Anas"), "malik ibn anas")

        # Yaḥyā ibn Ma'īn -> yahya ibn main
        self.assertEqual(ArabicTextNormalizer.normalize_transliteration("Yaḥyā ibn Ma‘īn"), "yahya ibn main")

        # Al-Zuhrī (Muḥammad ibn Muslim) -> al zuhri muhammad ibn muslim
        self.assertEqual(
            ArabicTextNormalizer.normalize_transliteration("Al-Zuhrī (Muḥammad ibn Muslim)"),
            "al zuhri muhammad ibn muslim"
        )

        # Šu'bah ibn al-Ḥajjāj -> shubah ibn al hajjaj
        self.assertEqual(
            ArabicTextNormalizer.normalize_transliteration("Šu'bah ibn al-Ḥajjāj"),
            "shubah ibn al hajjaj"
        )

    def test_non_merging_of_distinct_narrators(self):
        """
        CRITICAL ACCURACY REQUIREMENT:
        Normalization must NOT collapse distinct historical narrators whose names appear superficially close.
        """
        # 1. Ḥassān (حَسَّان) vs. Ḥusayn (حُسَيْن)
        # In unvocalized Arabic, حسان has Alef and حسين has Yeh.
        norm_hassan = ArabicTextNormalizer.normalize_arabic("حَسَّانُ بْنُ ثَابِتٍ")
        norm_husayn = ArabicTextNormalizer.normalize_arabic("حُسَيْنُ بْنُ عَلِيٍّ")
        self.assertEqual(norm_hassan, "حسان بن ثابت")
        self.assertEqual(norm_husayn, "حسين بن علي")
        self.assertNotEqual(norm_hassan, norm_husayn)

        # 2. Anas ibn Mālik (أَنَسُ بْنُ مَالِكٍ) vs. Mālik ibn Anas (مَالِكُ بْنُ أَنَسٍ)
        norm_anas = ArabicTextNormalizer.normalize_arabic("أَنَسُ بْنُ مَالِكٍ")
        norm_malik = ArabicTextNormalizer.normalize_arabic("مَالِكُ بْنُ أَنَسٍ")
        self.assertEqual(norm_anas, "انس بن مالك")
        self.assertEqual(norm_malik, "مالك بن انس")
        self.assertNotEqual(norm_anas, norm_malik)

        # 3. Sufyān al-Thawrī (سُفْيَانُ الثَّوْرِيُّ) vs. Sufyān ibn 'Uyaynah (سُفْيَانُ بْنُ عُيَيْنَةَ)
        norm_thawri = ArabicTextNormalizer.normalize_arabic("سُفْيَانُ الثَّوْرِيُّ")
        norm_uyaynah = ArabicTextNormalizer.normalize_arabic("سُفْيَانُ بْنُ عُيَيْنَةَ")
        self.assertEqual(norm_thawri, "سفيان الثوري")
        self.assertEqual(norm_uyaynah, "سفيان بن عيينه")
        self.assertNotEqual(norm_thawri, norm_uyaynah)

    def test_token_generation_for_search(self):
        """
        Verifies search token breakdown for search queries.
        """
        tokens_ar = ArabicTextNormalizer.generate_search_tokens("  الإمامُ   البُخَارِيُّ   ")
        self.assertEqual(tokens_ar, ["الامام", "البخاري"])

        tokens_en = ArabicTextNormalizer.generate_search_tokens("Ibn   Ḥajar  al-‘Asqalānī")
        self.assertEqual(tokens_en, ["ibn", "hajar", "al", "asqalani"])


if __name__ == "__main__":
    unittest.main()
