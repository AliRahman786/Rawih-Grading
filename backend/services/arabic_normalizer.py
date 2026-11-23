import re
import unicodedata
from typing import List, Optional, Set

# ==============================================================================
# SHARED DETERMINISTIC ARABIC NORMALIZER (1:1 PARITY WITH KOTLIN ArabicNormalizer.kt)
# ==============================================================================
# Strips Arabic diacritics/tashkeel (\u0617-\u061A, \u064B-\u0652, \u0670), tatweel (\u0640),
# and invisible zero-width formatting marks (\u200B-\u200F, \uFEFF)
STRICT_DIACRITICS_TATWEEL_PATTERN = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u0640\u200B-\u200F\uFEFF]")
STRICT_WHITESPACE_PATTERN = re.compile(r"\s+")
STRICT_ARABIC_CHAR_MAP = str.maketrans({
    "\u0623": "\u0627",  # أ -> ا
    "\u0625": "\u0627",  # إ -> ا
    "\u0622": "\u0627",  # آ -> ا
    "\u0671": "\u0627",  # ٱ -> ا
    "\u0649": "\u064A",  # ى -> ي
    "\u0629": "\u0647",  # ة -> ه
    "\u06CC": "\u064A",  # ی (Persian/Urdu Yeh) -> ي
    "\u06A9": "\u0643",  # ک (Persian/Urdu Keheh) -> ك
})


def normalize_arabic(text: Optional[str]) -> str:
    """
    Canonical deterministic Arabic normalization shared identically across:
    - Python Backend (`backend/services/arabic_normalizer.py`)
    - Offline ETL (`etl/ingest_to_neon.py`, `etl/debug_ingestion.py`)
    - Android Kotlin App (`com.example.util.ArabicNormalizer`)

    Rules (exact order):
    1. Strip all Arabic diacritics / tashkeel (\\u0617-\\u061A, \\u064B-\\u0652, \\u0670),
       tatweel (\\u0640), and zero-width markers (\\u200B-\\u200F, \\uFEFF).
    2. Unify Alef variants (أ, إ, آ, ٱ -> ا) and Persian/Urdu keyboard variants (ی -> ي, ک -> ك).
    3. Normalize Alef Maqsurah (ى -> ي) and Ta Marbuta (ة -> ه).
    4. Collapse multiple whitespace characters into a single space and trim.
    """
    if not text:
        return ""
    stripped = STRICT_DIACRITICS_TATWEEL_PATTERN.sub("", text)
    unified = stripped.translate(STRICT_ARABIC_CHAR_MAP)
    return STRICT_WHITESPACE_PATTERN.sub(" ", unified).strip()


# ==============================================================================
# UNICODE REGEX DEFINITIONS FOR ARABIC SCRIPT NORMALIZATION
# ==============================================================================

# 1. Tashkeel / Harakat (diacritics) & Quranic annotations:
# 1. Tashkeel / Harakat (pure vowel marks, shaddah, sukun, tanwin, tatweel):
# \u064B: Fathatan, \u064C: Dammatan, \u064D: Kasratan
# \u064E: Fatha, \u064F: Damma, \u0650: Kasra
# \u0651: Shaddah, \u0652: Sukun, \u0670: Superscript Alef (Dagger Alif), \u0640: Tatweel (Kashida)
# Quranic stop marks: \u0610-\u061A, \u06D6-\u06ED
HARAKAT_PATTERN = re.compile(
    r"[\u0610-\u061A\u064B-\u0652\u0670\u06D6-\u06ED\u0640]"
)

# Diacritics including decomposing marks
DIACRITICS_PATTERN = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]"
)

# 2. Punctuation (both Western and Arabic):
# Western: ! " # $ % & ' ( ) * + , - . / : ; < = > ? @ [ \ ] ^ _ ` { | } ~
# Arabic: \u060C (Arabic comma), \u061B (Arabic semicolon), \u061F (Arabic question mark),
# \u06D4 (Arabic full stop), brackets, quotes (« », “ ”, ‘ ’)
PUNCTUATION_PATTERN = re.compile(
    r"[\!\"\#\$\%\&\'\(\)\*\+\,\-\.\/\:\;\<\=\>\?\@\[\\\]\^\_\`\{\|\}\~"
    r"\u060C\u061B\u061F\u06D4\u00AB\u00BB\u201C\u201D\u2018\u2019\u2022\u2013\u2014]"
)

# 3. Transliteration diacritics mapping for Latin script search
# Converts academic transliteration letters (e.g. ḥ, ṣ, ḍ, ṭ, ẓ, ā, ī, ū) to ASCII
LATIN_TRANSLIT_MAP = {
    'ā': 'a', 'á': 'a', 'à': 'a', 'â': 'a',
    'ī': 'i', 'í': 'i', 'î': 'i',
    'ū': 'u', 'ú': 'u', 'û': 'u',
    'ḥ': 'h', 'h': 'h',
    'ṣ': 's', 's': 's', 'š': 'sh',
    'ḍ': 'd', 'd': 'd',
    'ṭ': 't', 't': 't',
    'ẓ': 'z', 'z': 'z',
    'ṯ': 'th',
    'ḏ': 'dh',
    'ġ': 'gh',
    '‘': '', '’': '', "'": '', '`': '',
}

# 4. Persian / Urdu / Eastern Arabic script letter variants mapping to Standard Arabic:
# ک (U+06A9 Persian Keheh) -> ك (U+0643 Arabic Kaf)
# گ (U+06AF Persian Gaf) -> ك / ج
# ی (U+06CC Persian/Urdu Yeh) -> ي (U+064A Arabic Yeh)
# ے (U+06D2 Urdu Yeh Barree) -> ي
# ه / ہ (U+06C1 Urdu Gol Heh) -> ه (U+0647 Arabic Heh)
# ة (Ta Marbutah) -> ه (in search queries to match both pronounced and paused forms)
# ى (Alif Maqsura U+0649) -> ي (U+064A)
EASTERN_ARABIC_MAP = {
    '\u06A9': '\u0643',  # Persian Keheh -> Arabic Kaf
    '\u06AF': '\u0643',  # Persian Gaf -> Arabic Kaf
    '\u06CC': '\u064A',  # Farsi Yeh -> Arabic Yeh
    '\u06D2': '\u064A',  # Urdu Yeh Barree -> Arabic Yeh
    '\u06C1': '\u0647',  # Urdu Heh Goal -> Arabic Heh
    '\u06BE': '\u0647',  # Do-chashmi heh -> Arabic Heh
    '\u0649': '\u064A',  # Alif Maqsura -> Yeh (e.g. موسى -> موسي, يحيى -> يحيي)
    '\u0629': '\u0647',  # Ta Marbutah -> Ha (e.g. عروة -> عروه, فاطمة -> فاطمه)
}

# 5. Alef and Hamza variants mapping:
# أ (U+0623 Alef with Hamza above) -> ا (U+0627 Bare Alef)
# إ (U+0625 Alef with Hamza below) -> ا
# آ (U+0622 Alef with Madda above) -> ا
# ٱ (U+0671 Alef Wasla) -> ا
# ء (U+0621 Isolated Hamza) -> preserved or mapped
# ئ (U+0626 Yeh with Hamza) -> ي
# ؤ (U+0624 Waw with Hamza) -> و
ALEF_HAMZA_MAP = {
    '\u0622': '\u0627',  # آ -> ا
    '\u0623': '\u0627',  # أ -> ا
    '\u0625': '\u0627',  # إ -> ا
    '\u0671': '\u0627',  # ٱ -> ا
    '\u0626': '\u064A',  # ئ -> ي
    '\u0624': '\u0648',  # ؤ -> و
}


class ArabicTextNormalizer:
    """
    Dedicated Arabic & Hadith Transliteration Text Normalizer.
    
    CRITICAL SCHOLARLY INTEGRITY PRINCIPLES:
    1. Two-Representation Architecture:
       - The original scholarly Arabic text (with authentic tashkeel, exact orthography,
         manuscript variations) is ALWAYS preserved verbatim in `canonical_name_arabic`
         and `page_text_arabic`.
       - A separate normalized representation is stored in `normalized_search_name` and
         `searchable_text` exclusively for fast, high-recall indexing and search matching.
    2. Identity Preservation:
       - Normalization strips orthographic noise (tashkeel, tatweel, alef hamzas) WITHOUT
         merging distinct historical narrators (e.g., 'حسان' and 'حسين' are never collapsed;
         'مالك بن أنس' and 'أنس بن مالك' retain their distinct token identities).
    """

    @classmethod
    def strip_diacritics(cls, text: str) -> str:
        """
        Removes all Arabic Harakat/Tashkeel (Fatha, Damma, Kasra, Tanwin, Sukun, Shaddah, Dagger Alif)
        and Tatweel (Kashida) while preserving base consonant letters (including Hamza carriers like أ, إ, ؤ, ئ).
        """
        if not text:
            return ""
        # Work directly on NFC to preserve composite Hamza characters (أ, إ, ؤ, ئ)
        nfc_text = unicodedata.normalize("NFC", text)
        return HARAKAT_PATTERN.sub("", nfc_text)

    @classmethod
    def normalize_alef_and_hamza(cls, text: str) -> str:
        """
        Unifies all Alef variations (أ, إ, آ, ٱ) into a bare Alef (ا),
        and normalizes Waw/Yeh Hamza chairs (ؤ -> و, ئ -> ي).
        """
        if not text:
            return ""
        chars = [ALEF_HAMZA_MAP.get(c, c) for c in text]
        return "".join(chars)

    @classmethod
    def normalize_persian_and_letter_variants(cls, text: str) -> str:
        """
        Normalizes regional letter variants (Farsi/Urdu Yeh and Keheh) and unifies
        Alif Maqsura (ى -> ي) and Ta Marbutah (ة -> ه) for consistent search matching.
        """
        if not text:
            return ""
        chars = [EASTERN_ARABIC_MAP.get(c, c) for c in text]
        return "".join(chars)

    @classmethod
    def clean_whitespace_and_punctuation(cls, text: str) -> str:
        """
        Removes Arabic and Latin punctuation, expands common separator symbols,
        and collapses multiple whitespaces into a single space.
        """
        if not text:
            return ""
        # Replace punctuation with single space
        cleaned = PUNCTUATION_PATTERN.sub(" ", text)
        # Collapse multiple spaces and trim
        return re.sub(r"\s+", " ", cleaned).strip()

    @classmethod
    def normalize_arabic(cls, text: str) -> str:
        """
        Full Arabic normalization pipeline for index creation and search queries:
        1. Strips all diacritics (Harakat) and Tatweel.
        2. Normalizes Alef variations (أ, إ, آ, ٱ -> ا).
        3. Normalizes Alif Maqsura (ى -> ي).
        4. Normalizes Ta Marbutah (ة -> ه).
        5. Normalizes Persian / Urdu letter variants (ک -> ك, ی -> ي).
        6. Cleans punctuation and normalizes whitespace.
        """
        if not text:
            return ""

        step1 = cls.strip_diacritics(text)
        step2 = cls.normalize_alef_and_hamza(step1)
        step3 = cls.normalize_persian_and_letter_variants(step2)
        step4 = cls.clean_whitespace_and_punctuation(step3)
        return step4

    @classmethod
    def normalize_transliteration(cls, text: str) -> str:
        """
        Normalizes academic English / Roman Urdu transliterations:
        - Replaces accented letters: ā, ī, ū, ḥ, ṣ, ḍ, ṭ, ẓ -> a, i, u, h, s, d, t, z.
        - Removes apostrophes/glottal stops: 'ayn (ع) and hamza (ء) markers (' or ‘ or ’).
        - Unifies 'bin' and 'ibn' -> 'ibn' for consistent patronymic matching (e.g. 'Muhammad bin Ismail' -> 'muhammad ibn ismail').
        - Unifies common Roman Urdu / English spelling variations:
          - 'mohammed' / 'mohamad' / 'mohammad' -> 'muhammad'
          - 'uthman' / 'usman' -> 'uthman'
          - 'ali' / 'aly' -> 'ali'
          - 'abu' / 'abou' -> 'abu'
        - Collapses whitespace and lowercases.
        """
        if not text:
            return ""

        lowered = text.lower()
        chars = [LATIN_TRANSLIT_MAP.get(c, c) for c in lowered]
        joined = "".join(chars)
        # Remove any remaining non-alphanumeric punctuation
        cleaned = re.sub(r"[^a-z0-9\s]", " ", joined)
        tokens = cleaned.split()

        # Normalize patronymics and common phonetics
        normalized_tokens = []
        for t in tokens:
            if t in ("bin", "ibn", "b"):
                normalized_tokens.append("ibn")
            elif t in ("mohammed", "mohamad", "mohammad", "mohamed"):
                normalized_tokens.append("muhammad")
            elif t in ("usman", "osman"):
                normalized_tokens.append("uthman")
            elif t in ("ismail", "ismaeel", "esmail"):
                normalized_tokens.append("ismail")
            elif t in ("abou", "abo"):
                normalized_tokens.append("abu")
            elif t in ("zuhri", "al-zuhri", "alzuhri", "zohri"):
                normalized_tokens.append("zuhri")
            else:
                normalized_tokens.append(t)

        return " ".join(normalized_tokens)

    @classmethod
    def generate_search_tokens(cls, query: str) -> List[str]:
        """
        Generates individual searchable tokens from a user query, handling both Arabic
        and English/transliterated input.
        """
        if not query:
            return []

        # Check if query contains Arabic characters
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", query))

        if has_arabic:
            normalized = cls.normalize_arabic(query)
        else:
            normalized = cls.normalize_transliteration(query)

        tokens = [t for t in normalized.split(" ") if len(t) > 0]
        return tokens
