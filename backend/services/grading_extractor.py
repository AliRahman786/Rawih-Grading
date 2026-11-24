"""
100% Deterministic, Zero-Hallucination Verbatim Jarh wa Ta'dil Keyword Extractor.

STRICT INTEGRITY RULES:
1. ZERO LLM / AI calls — pure Python compiled Unicode regex over verbatim Arabic text.
2. Verbatim Extraction Only — only emits grading terms literally attested in `verbatim_arabic`.
3. Negation Awareness & Longest-Match-First — negated phrases (`ليس بمتروك`, `لا بأس به`,
   `ليس به بأس`, `ليس بثقة`, `غير ثقة`, `ليس بضعيف`) are matched as complete spans before
   single words, and overlapping sub-matches inside an already-claimed span are never emitted.
4. Exact Character Offsets — returns `(start_index, end_index)` directly into `verbatim_arabic`
   so the Android UI can highlight exact phrases inline via `buildAnnotatedString`.
"""

import re
from typing import Dict, List, Pattern, Tuple

# Arabic diacritics / tashkeel & tatweel permitted optionally between Arabic base letters
_OPTIONAL_TASHKEEL = r"[\u0617-\u061A\u064B-\u065F\u0670\u0640]*"

# Word boundaries ensuring matches do not slice inside larger Arabic words
_ARABIC_WORD_LEFT_BOUNDARY = r"(?<![\u0621-\u064A\u0671\u064B-\u065F\u0670\u06CC\u06A9])"
_ARABIC_WORD_RIGHT_BOUNDARY = r"(?![\u0621-\u064A\u0671\u064B-\u065F\u0670\u06CC\u06A9])"

# Character equivalence classes for tashkeel-tolerant verbatim scanning
_CHAR_CLASSES: Dict[str, str] = {
    "ا": "[اأإآٱ]",
    "أ": "[اأإآٱ]",
    "إ": "[اأإآٱ]",
    "آ": "[اأإآٱ]",
    "ٱ": "[اأإآٱ]",
    "ة": "[ةه]",
    "ه": "[هة]",
    "ي": "[يىی]",
    "ى": "[يىی]",
    "ئ": "[ئءي]",
    "ك": "[كک]",
}

# Closed curated dictionary of classical Jarh wa Ta'dil Arabic grading phrases:
# (canonical_term, category) where category in {"tadil", "jarh", "neutral"}.
# Automatically sorted longest-match-first at module load so multi-word and negated phrases
# ALWAYS claim their span before shorter sub-terms.
RAW_GRADING_DICTIONARY: List[Tuple[str, str]] = [
    # --- Ta'dil (Positive / Trustworthy, including negated Jarh -> Ta'dil) ---
    ("ثقة ثبت حجة", "tadil"),
    ("ثقة ثبت", "tadil"),
    ("ثقة حافظ", "tadil"),
    ("ثقة مأمون", "tadil"),
    ("ثقة حجة", "tadil"),
    ("ليس بمتروك", "tadil"),
    ("ليس بضعيف", "tadil"),
    ("ليس به بأس", "tadil"),
    ("لا بأس به", "tadil"),
    ("صالح الحديث", "tadil"),
    ("ثقة", "tadil"),
    ("صدوق", "tadil"),
    ("عدل", "tadil"),
    ("حجة", "tadil"),
    ("إمام", "tadil"),

    # --- Jarh (Weak / Criticized, including negated Ta'dil -> Jarh) ---
    ("روى الموضوعات", "jarh"),
    ("متروك الحديث", "jarh"),
    ("يضع الحديث", "jarh"),
    ("ضعيف الحديث", "jarh"),
    ("منكر الحديث", "jarh"),
    ("واهي الحديث", "jarh"),
    ("لين الحديث", "jarh"),
    ("مجهول العين", "jarh"),
    ("مجهول الحال", "jarh"),
    ("ليس بثقة", "jarh"),
    ("غير ثقة", "jarh"),
    ("ضعيف جدا", "jarh"),
    ("سيئ الحفظ", "jarh"),
    ("متروك", "jarh"),
    ("موضوع", "jarh"),
    ("كذاب", "jarh"),
    ("وضاع", "jarh"),
    ("ضعيف", "jarh"),
    ("مجهول", "jarh"),
    ("مدلس", "jarh"),
    ("مختلط", "jarh"),
    ("ساقط", "jarh"),
]


def _compile_verbatim_phrase_regex(phrase: str) -> Pattern[str]:
    """
    Compiles a regex that matches `phrase` directly in vocalized or unvocalized Arabic text,
    allowing optional tashkeel/tatweel between letters and flexible whitespace between words,
    while enforcing strict Arabic word boundaries.
    """
    tokens = [tok for tok in phrase.strip().split() if tok]
    token_regexes: List[str] = []
    for tok in tokens:
        letter_parts: List[str] = []
        for ch in tok:
            # Skip any diacritics in the canonical phrase itself
            if re.match(r"[\u064B-\u065F\u0670\u0640]", ch):
                continue
            char_pat = _CHAR_CLASSES.get(ch, re.escape(ch))
            letter_parts.append(f"{char_pat}{_OPTIONAL_TASHKEEL}")
        token_regexes.append("".join(letter_parts))
    phrase_body = r"\s+".join(token_regexes)
    # Allow classical Arabic attached conjunction proclitics (`و` / `ف`, e.g. `ولا بأس به`, `وليس بضعيف`, `وغير ثقة`)
    proclitic = rf"(?:[وف]{_OPTIONAL_TASHKEEL})?"
    return re.compile(
        f"{_ARABIC_WORD_LEFT_BOUNDARY}{proclitic}({phrase_body}){_ARABIC_WORD_RIGHT_BOUNDARY}"
    )


# Sort dictionary longest-match-first by character length (then multi-word priority)
_COMPILED_GRADING_PATTERNS: List[Tuple[str, str, Pattern[str]]] = [
    (term, category, _compile_verbatim_phrase_regex(term))
    for term, category in sorted(
        RAW_GRADING_DICTIONARY,
        key=lambda item: (-len(item[0].replace(" ", "")), -len(item[0].split()), item[0]),
    )
]


def _overlaps(start: int, end: int, claimed_spans: List[Tuple[int, int]]) -> bool:
    for c_start, c_end in claimed_spans:
        if start < c_end and end > c_start:
            return True
    return False


def extract_verbatim_gradings(verbatim_arabic: str) -> List[Dict[str, object]]:
    """
    Scans ONLY `verbatim_arabic` deterministically for classical Jarh wa Ta'dil phrases.
    - Longest phrases & negation-aware compounds are matched first.
    - Overlapping sub-matches are strictly rejected (e.g. `ليس بمتروك` blocks `متروك`,
      `ليس بثقة` blocks `ثقة`).
    - Returns matches sorted by `start_index` ascending with exact character offsets into
      `verbatim_arabic` for inline UI highlighting.
    """
    if not verbatim_arabic:
        return []

    claimed_spans: List[Tuple[int, int]] = []
    extracted: List[Dict[str, object]] = []

    for canonical_term, category, pattern in _COMPILED_GRADING_PATTERNS:
        for match in pattern.finditer(verbatim_arabic):
            start, end = match.span(1)
            if start >= end:
                continue
            if _overlaps(start, end, claimed_spans):
                continue
            claimed_spans.append((start, end))
            extracted.append(
                {
                    "keyword_verbatim": verbatim_arabic[start:end],
                    "canonical_term": canonical_term,
                    "category": category,
                    "start_index": start,
                    "end_index": end,
                }
            )

    extracted.sort(key=lambda item: (int(item["start_index"]), int(item["end_index"])))
    return extracted
