"""
Canonical deterministic Arabic normalization & exact narrator word-boundary regex helpers.
Re-exports from `backend.services.arabic_normalizer` to maintain a single source of truth.
"""

from backend.services.arabic_normalizer import (
    ArabicTextNormalizer,
    STRICT_ARABIC_CHAR_MAP,
    STRICT_DIACRITICS_TATWEEL_PATTERN,
    STRICT_IBN_TOKEN_PATTERN,
    STRICT_WHITESPACE_PATTERN,
    build_exact_narrator_regex,
    build_word_boundary_token_regex,
    has_arabic_script,
    normalize_arabic,
    transliterate_latin_to_arabic,
)

__all__ = [
    "ArabicTextNormalizer",
    "STRICT_ARABIC_CHAR_MAP",
    "STRICT_DIACRITICS_TATWEEL_PATTERN",
    "STRICT_IBN_TOKEN_PATTERN",
    "STRICT_WHITESPACE_PATTERN",
    "build_exact_narrator_regex",
    "build_word_boundary_token_regex",
    "has_arabic_script",
    "normalize_arabic",
    "transliterate_latin_to_arabic",
]
