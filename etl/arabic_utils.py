"""
100% Deterministic Arabic Text Normalization & Verbatim Jarh wa Ta'dil Grading Extractor.

ZERO AI / LLM calls — pure Python Unicode normalization and compiled regex matching.
Reuses and extends the classical Jarh wa Ta'dil grading dictionary from
`backend/services/grading_extractor.py` with three scholarly tiers:
  - `ta_dil`: positive / trustworthy evaluations (including negated jarh)
  - `caution`: intermediate / conditional / methodological cautions
  - `jarh`: weak / criticized / rejected evaluations (including negated ta'dil)
"""

from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Pattern, Tuple

# Arabic-Indic (٠-٩) and Extended Arabic-Indic / Persian (۰-۹) digits -> ASCII 0-9
_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# All Arabic tashkeel / harakat / Quranic annotation marks, tatweel, and invisible zero-width marks:
#   \u0610-\u061A : Arabic honorific / small signs
#   \u064B-\u065F : Fathatan..Wavy Hamza Below (all standard tashkeel)
#   \u0670        : Superscript Alef (dagger alef)
#   \u06D6-\u06ED : Quranic pause / annotation marks
#   \u0640        : Tatweel (kashida)
#   \u200B-\u200F, \uFEFF : Zero-width / directional formatting marks
_DIACRITICS_AND_TATWEEL_RE = re.compile(
    r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640\u200B-\u200F\uFEFF]"
)

# Canonical Arabic letter normalization map (plus Persian/Urdu keyboard variants)
_ARABIC_NORM_TRANSLATION = str.maketrans(
    {
        "\u0623": "\u0627",  # أ -> ا
        "\u0625": "\u0627",  # إ -> ا
        "\u0622": "\u0627",  # آ -> ا
        "\u0671": "\u0627",  # ٱ -> ا
        "\u0629": "\u0647",  # ة -> ه
        "\u0649": "\u064A",  # ى -> ي
        "\u0624": "\u0648",  # ؤ -> و
        "\u0626": "\u064A",  # ئ -> ي
        "\u06CC": "\u064A",  # ی (Persian/Urdu Yeh) -> ي
        "\u06D2": "\u064A",  # ے (Urdu Yeh Barree) -> ي
        "\u06A9": "\u0643",  # ک (Persian/Urdu Keheh) -> ك
        "\u06AF": "\u0643",  # گ (Persian Gaf) -> ك
        "\u06C1": "\u0647",  # ہ (Urdu Heh Goal) -> ه
        "\u06BE": "\u0647",  # ھ (Do-chashmi Heh) -> ه
    }
)

# Preserve Arabic base letters (\u0621-\u064A), ASCII digits (0-9), ASCII letters (A-Za-z), and spaces;
# replace stray punctuation and symbols with a space so adjacent words never merge.
_STRAY_PUNCT_RE = re.compile(r"[^\u0621-\u064A0-9A-Za-z\s]+")
_WHITESPACE_RE = re.compile(r"\s+")

# Optional diacritics / tatweel permitted between base Arabic letters during verbatim scanning
_OPTIONAL_TASHKEEL = r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]*"

# Strict Arabic word boundaries so grading phrases never slice inside larger Arabic words
# (e.g. prevents `واه` matching inside `رواه`, or `عدل` inside `التعديل`)
_ARABIC_LEFT_BOUNDARY = r"(?<![\u0621-\u064A\u0671\u064B-\u065F\u0670\u06CC\u06A9])"
_ARABIC_RIGHT_BOUNDARY = r"(?![\u0621-\u064A\u0671\u064B-\u065F\u0670\u06CC\u06A9])"

# Character equivalence classes aligned with `normalize_arabic` for diacritic-tolerant verbatim scanning
_CHAR_EQUIV_CLASSES: Dict[str, str] = {
    "ا": "[اأإآٱ]",
    "أ": "[اأإآٱ]",
    "إ": "[اأإآٱ]",
    "آ": "[اأإآٱ]",
    "ٱ": "[اأإآٱ]",
    "ة": "[ةهہ]",
    "ه": "[هةہ]",
    "ي": "[يىیئ]",
    "ى": "[يىیئ]",
    "ئ": "[ئءيىی]",
    "و": "[وؤ]",
    "ؤ": "[ؤو]",
    "ك": "[كک]",
}

# Curated classical Jarh wa Ta'dil grading dictionary (canonical_phrase, category).
# Combines the negation-aware lexicon from `backend/services/grading_extractor.py`
# with the full 3-tier scholarly taxonomy (`ta_dil`, `caution`, `jarh`).
# Automatically sorted longest-match-first at module load so negated/compound phrases
# ALWAYS claim their span before shorter sub-terms.
GRADING_DICTIONARY: List[Tuple[str, str]] = [
    # --- Positive / Ta'dil (including negated Jarh -> Ta'dil) ---
    ("ثقة ثبت حجة", "ta_dil"),
    ("ثقة ثبت", "ta_dil"),
    ("ثقة حافظ", "ta_dil"),
    ("ثقة مأمون", "ta_dil"),
    ("ثقة حجة", "ta_dil"),
    ("ليس بمتروك", "ta_dil"),
    ("ليس بضعيف", "ta_dil"),
    ("ليس به بأس", "ta_dil"),
    ("لا بأس به", "ta_dil"),
    ("صالح الحديث", "ta_dil"),
    ("حسن الحديث", "ta_dil"),
    ("ثقة", "ta_dil"),
    ("ثبت", "ta_dil"),
    ("حافظ", "ta_dil"),
    ("إمام", "ta_dil"),
    ("صدوق", "ta_dil"),
    ("عدل", "ta_dil"),
    ("حجة", "ta_dil"),
    # --- Caution / Conditional / Intermediate ---
    ("مجهول الحال", "caution"),
    ("لين الحديث", "caution"),
    ("سيئ الحفظ", "caution"),
    ("فيه نظر", "caution"),
    ("مدلس", "caution"),
    ("مختلط", "caution"),
    ("مقبول", "caution"),
    ("مستور", "caution"),
    # --- Weak / Jarh (including negated Ta'dil -> Jarh) ---
    ("روى الموضوعات", "jarh"),
    ("متروك الحديث", "jarh"),
    ("يضع الحديث", "jarh"),
    ("ضعيف الحديث", "jarh"),
    ("منكر الحديث", "jarh"),
    ("واهي الحديث", "jarh"),
    ("مجهول العين", "jarh"),
    ("ليس بشيء", "jarh"),
    ("ليس بثقة", "jarh"),
    ("غير ثقة", "jarh"),
    ("ضعيف جدا", "jarh"),
    ("متروك", "jarh"),
    ("موضوع", "jarh"),
    ("كذاب", "jarh"),
    ("وضاع", "jarh"),
    ("ضعيف", "jarh"),
    ("مجهول", "jarh"),
    ("ساقط", "jarh"),
    ("واه", "jarh"),
]


def to_western_digits(text: Optional[str]) -> str:
    """Converts Arabic-Indic (٠-٩) and Extended Arabic-Indic (۰-۹) digits to ASCII 0-9."""
    if not text:
        return ""
    return text.translate(_DIGIT_TRANSLATION)


def normalize_arabic(text: Optional[str]) -> str:
    """
    Deterministic Arabic text normalizer for SQLite FTS5 indexing and search:
      1. Applies Unicode NFC normalization and converts Arabic-Indic digits to Western 0-9.
      2. Strips all tashkeel/diacritics (\\u064B-\\u065F, \\u0670, \\u06D6-\\u06ED, \\u0610-\\u061A),
         tatweel (\\u0640), and zero-width markers.
      3. Normalizes أ/إ/آ/ٱ -> ا; ة -> ه; ى -> ي; ؤ -> و; ئ -> ي (and Persian/Urdu variants).
      4. Strips stray punctuation while preserving Arabic letters, ASCII letters, and digits.
      5. Collapses all whitespace into single spaces and trims ends.
    """
    if not text:
        return ""
    nfc = unicodedata.normalize("NFC", text)
    western = to_western_digits(nfc)
    stripped = _DIACRITICS_AND_TATWEEL_RE.sub("", western)
    unified = stripped.translate(_ARABIC_NORM_TRANSLATION)
    no_punct = _STRAY_PUNCT_RE.sub(" ", unified)
    return _WHITESPACE_RE.sub(" ", no_punct).strip()


def _compile_grading_pattern(phrase: str) -> Pattern[str]:
    """
    Compiles a normalization-equivalent regex over original Arabic text that:
      - Matches vocalized or unvocalized Arabic identically to `normalize_arabic`.
      - Tolerates optional Arabic conjunction proclitics (`و` / `ف`) before the phrase.
      - Enforces strict Arabic word boundaries on both sides.
    """
    tokens = [tok for tok in phrase.strip().split() if tok]
    token_patterns: List[str] = []
    for tok in tokens:
        letter_parts: List[str] = []
        for ch in tok:
            if _DIACRITICS_AND_TATWEEL_RE.match(ch):
                continue
            char_class = _CHAR_EQUIV_CLASSES.get(ch, re.escape(ch))
            letter_parts.append(f"{char_class}{_OPTIONAL_TASHKEEL}")
        token_patterns.append("".join(letter_parts))

    phrase_body = r"\s+".join(token_patterns)
    proclitic = rf"(?:[وف]{_OPTIONAL_TASHKEEL})?"
    return re.compile(
        f"{_ARABIC_LEFT_BOUNDARY}{proclitic}({phrase_body}){_ARABIC_RIGHT_BOUNDARY}"
    )


# Pre-compile patterns longest-match-first so multi-word and negated phrases take strict priority
_COMPILED_GRADING_PATTERNS: List[Tuple[str, str, str, Pattern[str]]] = [
    (term, normalize_arabic(term), category, _compile_grading_pattern(term))
    for term, category in sorted(
        GRADING_DICTIONARY,
        key=lambda item: (-len(item[0].replace(" ", "")), -len(item[0].split()), item[0]),
    )
]


def _overlaps(start: int, end: int, claimed_spans: List[Tuple[int, int]]) -> bool:
    for c_start, c_end in claimed_spans:
        if start < c_end and end > c_start:
            return True
    return False


def extract_grading_tags(text: Optional[str]) -> List[Dict[str, object]]:
    """
    Deterministic verbatim Jarh wa Ta'dil grading extractor.

    Scans `text` using normalization-equivalent, longest-match-first, negation-aware regexes
    so vocalized or unvocalized classical Arabic phrases are matched accurately without
    overlapping sub-matches (e.g., `ليس بثقة` emits `jarh` and never `ثقة`).

    Returns a deduplicated list of dicts sorted ascending by `start_index`:
        {
            "keyword_verbatim": <exact verbatim slice from text>,
            "canonical_term": <canonical classical phrase>,
            "category": "ta_dil" | "caution" | "jarh",
            "start_index": <int>,
            "end_index": <int>,
        }
    """
    if not text:
        return []

    claimed_spans: List[Tuple[int, int]] = []
    raw_matches: List[Dict[str, object]] = []

    for canonical_term, norm_key, category, pattern in _COMPILED_GRADING_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span(1)
            if start >= end:
                continue
            if _overlaps(start, end, claimed_spans):
                continue
            claimed_spans.append((start, end))
            raw_matches.append(
                {
                    "keyword_verbatim": text[start:end],
                    "canonical_term": canonical_term,
                    "category": category,
                    "start_index": start,
                    "end_index": end,
                    "_dedupe_key": (norm_key, category),
                }
            )

    # Sort by exact position in the source passage, then deduplicate by (canonical_norm, category)
    raw_matches.sort(key=lambda item: (int(item["start_index"]), int(item["end_index"])))

    deduped: List[Dict[str, object]] = []
    seen_keys = set()
    for item in raw_matches:
        key = item.pop("_dedupe_key")
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(item)

    return deduped
