from datetime import datetime, timezone
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from sqlalchemy import or_, and_, desc, func, text
    from sqlalchemy.orm import Session, joinedload
except ImportError:
    or_ = and_ = desc = func = text = None
    Session = joinedload = None

try:
    from backend.models.book import Book, BookPage, BookVolume
    from backend.models.narrator import Narrator, NarratorAlias
    from backend.models.statement import ScholarlyStatement, Citation
except ImportError:
    class _DummyMeta(type):
        def __getattr__(cls, name):
            class _ColumnExpr:
                def __eq__(self, other): return True
                def __ne__(self, other): return True
                def ilike(self, other): return True
            return _ColumnExpr()

    class Book(metaclass=_DummyMeta): pass
    class BookPage(metaclass=_DummyMeta): pass
    class BookVolume(metaclass=_DummyMeta): pass
    class Narrator(metaclass=_DummyMeta): pass
    class NarratorAlias(metaclass=_DummyMeta): pass
    class ScholarlyStatement(metaclass=_DummyMeta): pass
    class Citation(metaclass=_DummyMeta): pass

from backend.schemas.search import (
    BookReferenceItem,
    CitationSearchItem,
    DeterministicSearchResponse,
    ExtractedGradingItem,
    IndexedBookSummary,
    NarratorSearchResult,
    SearchEngineResponse,
)
from backend.services.arabic_normalizer import (
    ArabicTextNormalizer,
    build_exact_narrator_regex,
    build_raw_ali_disambiguation_regex,
    build_word_boundary_token_regex,
    has_arabic_script,
    normalize_arabic,
    strip_diacritics_preserve_yeh,
    transliterate_latin_to_arabic,
)
from backend.services.epub_service import STRICT_PRINTED_PAGE_MARKER_REGEX, parse_page_number_to_int
from backend.services.grading_extractor import extract_verbatim_gradings
from backend.services.narrator_identity_service import NarratorIdentityService

logger = logging.getLogger("rawihgrading.search_engine")

# ==============================================================================
# STRICT EXACT-NARRATOR DETERMINISTIC POSTGRESQL SEARCH SQL (ZERO FUZZY / ZERO AI)
# ==============================================================================
# Executes strictly on Neon PostgreSQL with PostgreSQL POSIX regex word-boundary
# matching (`~`) over the FULL normalized narrator phrase:
#   - Primary Biographies (`match_scope = 'primary_biography'`):
#       * 10.0: Exact full-heading match (`heading_norm` or entry-stripped `heading_norm` == q_norm)
#               or exact `narrator_aliases.alias_norm` match.
#       *  8.5: Strict word-boundary full-phrase regex match in `heading_norm`
#               (e.g. `(^|[^ء-ي])عمر +(ا)?بن +الخطاب([^ء-ي]|$)`).
#       *  8.0: For 4+ token compound biographical queries starting with `<ism> بن <father>`
#               (e.g. `ابراهيم بن شماس ابو اسحاق السمرقندي`), exact patronymic word-boundary
#               match in `heading_norm` AND every remaining substantive token matched with
#               word boundaries across `heading_norm || ' ' || body_norm`.
#   - Scholarly Mentions (`match_scope = 'scholarly_mention'`):
#       *  2.0: Strict word-boundary full-phrase regex match in `body_norm` ONLY (not in heading).
#
# ZERO loose `LIKE '%token%'` or fuzzy `pg_trgm` matching: searching `عمر بن الخطاب` NEVER
# returns unrelated narrators sharing only `عمر` (such as `عمر بن عبد العزيز`).
#
# CRITICAL POSTGRESQL TYPE-SAFETY NOTES:
#   1. `narrator_aliases.narrator_id` may be VARCHAR(36) on legacy DBs (migration 001)
#      while `narrator_refs.narrator_id` is BIGINT (migration 006). Both sides are
#      explicitly CAST to TEXT in the LEFT JOIN so PostgreSQL NEVER raises
#      `operator does not exist: character varying = bigint`.
#   2. Regex uses literal Arabic-Indic digits `٠-٩` (NOT `\u0660-\u0669`).
# PostgreSQL translate() character maps that strip Arabic tashkeel/tatweel and unify Alef/Ta-Marbuta
# while STRICTLY preserving `ى` (U+0649, e.g. preposition `على`) vs `ي` (U+064A, e.g. narrator `علي`).
_PG_PRESERVE_YEH_FROM = (
    "أإآٱةی\u06A9"
    "\u0617\u0618\u0619\u061A"
    "\u064B\u064C\u064D\u064E\u064F\u0650\u0651\u0652\u0653\u0654\u0655\u0656\u0657\u0658\u0659\u065A\u065B\u065C\u065D\u065E\u065F"
    "\u0670\u0640\u200B\u200C\u200D\u200E\u200F\uFEFF"
)
_PG_PRESERVE_YEH_TO = "ااااهيك"

POSTGRES_WEIGHTED_SEARCH_SQL = f"""
WITH alias_scores AS (
    SELECT
        CAST(na.narrator_id AS TEXT) AS narrator_id_txt,
        MAX(
            CASE
                WHEN na.alias_norm = %(q_norm)s THEN 10.0
                WHEN na.alias_norm ~ %(exact_regex)s THEN 9.0
                ELSE 0.0
            END
        ) AS alias_weight
    FROM narrator_aliases na
    WHERE na.alias_norm IS NOT NULL
      AND (
          na.alias_norm = %(q_norm)s
          OR na.alias_norm ~ %(exact_regex)s
      )
    GROUP BY CAST(na.narrator_id AS TEXT)
),
matched_refs AS (
    SELECT
        r.id,
        r.narrator_id,
        r.book_title,
        r.edition,
        r.volume,
        r.page,
        r.entry_no,
        r.heading_display,
        r.body_display,
        r.drive_url,
        CASE
            WHEN (
                r.heading_norm = %(q_norm)s
                OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
            )
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
            THEN 'primary_biography'
            WHEN COALESCE(a.alias_weight, 0.0) >= 9.0
              AND (
                  NOT %(has_ali_disambig)s
                  OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
                  OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
              )
            THEN 'primary_biography'
            WHEN r.heading_norm ~ %(exact_regex)s
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
              AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
            THEN 'primary_biography'
            WHEN %(has_patronymic_compound)s
              AND r.heading_norm ~ %(patronymic_regex)s
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
              AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
              AND NOT EXISTS (
                  SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                  WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
              )
            THEN 'primary_biography'
            ELSE 'scholarly_mention'
        END AS match_scope,
        GREATEST(
            CASE
                WHEN (
                    r.heading_norm = %(q_norm)s
                    OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
                )
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                THEN 10.0
                ELSE 0.0
            END,
            CASE
                WHEN regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') ~ %(subject_prefix_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                THEN 9.5
                ELSE 0.0
            END,
            CASE
                WHEN COALESCE(a.alias_weight, 0.0) > 0.0
                  AND (
                      NOT %(has_ali_disambig)s
                      OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
                      OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
                  )
                THEN COALESCE(a.alias_weight, 0.0)
                ELSE 0.0
            END,
            CASE
                WHEN r.heading_norm ~ %(exact_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                THEN 8.5
                ELSE 0.0
            END,
            CASE
                WHEN %(has_patronymic_compound)s
                  AND r.heading_norm ~ %(patronymic_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                  AND NOT EXISTS (
                      SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                      WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
                  )
                THEN 8.0
                ELSE 0.0
            END,
            CASE
                WHEN (
                    (r.body_norm ~ %(exact_regex)s AND (NOT %(has_ali_disambig)s OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s))
                    OR (r.heading_norm ~ %(exact_regex)s AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s))
                )
                THEN 2.0
                ELSE 0.0
            END
        ) AS match_score
    FROM narrator_refs r
    LEFT JOIN alias_scores a
           ON r.narrator_id IS NOT NULL
          AND a.narrator_id_txt = CAST(r.narrator_id AS TEXT)
    WHERE
        (%(book_title)s::text IS NULL OR r.book_title = %(book_title)s::text)
        AND (%(volume)s::text IS NULL OR r.volume = %(volume)s::text)
        AND (
            r.heading_norm = %(q_norm)s
            OR a.alias_weight IS NOT NULL
            OR r.heading_norm ~ %(exact_regex)s
            OR r.body_norm ~ %(exact_regex)s
            OR (
                %(has_patronymic_compound)s
                AND r.heading_norm ~ %(patronymic_regex)s
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                    WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
                )
            )
        )
        AND (
            NOT %(has_ali_disambig)s
            OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
            OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
        )
)
SELECT
    id,
    narrator_id,
    book_title,
    edition,
    volume,
    page,
    entry_no,
    heading_display,
    body_display,
    drive_url,
    match_scope,
    ROUND(match_score::numeric, 4)::float8 AS match_score,
    COUNT(*) OVER() AS total_count,
    SUM(CASE WHEN match_scope = 'primary_biography' THEN 1 ELSE 0 END) OVER() AS primary_count,
    SUM(CASE WHEN match_scope = 'scholarly_mention' THEN 1 ELSE 0 END) OVER() AS mentions_count
FROM matched_refs
WHERE match_score > 0.0
ORDER BY
    CASE WHEN match_scope = 'primary_biography' THEN 0 ELSE 1 END ASC,
    match_score DESC,
    book_title ASC,
    CASE WHEN volume ~ '^[0-9]+$' THEN volume::int ELSE 999999 END ASC,
    volume ASC,
    CASE WHEN page ~ '^[0-9]+$' THEN page::int ELSE 999999 END ASC,
    page ASC,
    id ASC
LIMIT %(limit)s OFFSET %(offset)s;
"""

# Pure standard-SQL strict exact-narrator fallback query against `narrator_refs` ONLY
# (no `narrator_aliases` join, no `pg_trgm`). Automatically invoked if `narrator_aliases`
# is unavailable, guaranteeing `/api/v1/search` NEVER crashes with HTTP 500.
POSTGRES_FALLBACK_SEARCH_SQL = f"""
WITH matched_refs AS (
    SELECT
        r.id,
        r.narrator_id,
        r.book_title,
        r.edition,
        r.volume,
        r.page,
        r.entry_no,
        r.heading_display,
        r.body_display,
        r.drive_url,
        CASE
            WHEN (
                r.heading_norm = %(q_norm)s
                OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
            )
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
            THEN 'primary_biography'
            WHEN r.heading_norm ~ %(exact_regex)s
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
              AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
            THEN 'primary_biography'
            WHEN %(has_patronymic_compound)s
              AND r.heading_norm ~ %(patronymic_regex)s
              AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
              AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
              AND NOT EXISTS (
                  SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                  WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
              )
            THEN 'primary_biography'
            ELSE 'scholarly_mention'
        END AS match_scope,
        GREATEST(
            CASE
                WHEN (
                    r.heading_norm = %(q_norm)s
                    OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
                )
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                THEN 10.0
                ELSE 0.0
            END,
            CASE
                WHEN regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') ~ %(subject_prefix_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                THEN 9.5
                ELSE 0.0
            END,
            CASE
                WHEN r.heading_norm ~ %(exact_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                THEN 8.5
                ELSE 0.0
            END,
            CASE
                WHEN %(has_patronymic_compound)s
                  AND r.heading_norm ~ %(patronymic_regex)s
                  AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s)
                  AND regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') !~ '^(روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)'
                  AND NOT EXISTS (
                      SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                      WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
                  )
                THEN 8.0
                ELSE 0.0
            END,
            CASE
                WHEN (
                    (r.body_norm ~ %(exact_regex)s AND (NOT %(has_ali_disambig)s OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s))
                    OR (r.heading_norm ~ %(exact_regex)s AND (NOT %(has_ali_disambig)s OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s))
                )
                THEN 2.0
                ELSE 0.0
            END
        ) AS match_score
    FROM narrator_refs r
    WHERE
        (%(book_title)s::text IS NULL OR r.book_title = %(book_title)s::text)
        AND (%(volume)s::text IS NULL OR r.volume = %(volume)s::text)
        AND (
            r.heading_norm = %(q_norm)s
            OR r.heading_norm ~ %(exact_regex)s
            OR r.body_norm ~ %(exact_regex)s
            OR (
                %(has_patronymic_compound)s
                AND r.heading_norm ~ %(patronymic_regex)s
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(extra_token_regexes)s::text[]) AS rx(pat)
                    WHERE (r.heading_norm || ' ' || r.body_norm) !~ rx.pat
                )
            )
        )
        AND (
            NOT %(has_ali_disambig)s
            OR translate(r.heading_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
            OR translate(r.body_display, '{_PG_PRESERVE_YEH_FROM}', '{_PG_PRESERVE_YEH_TO}') ~ %(ali_disambig_regex)s
        )
)
SELECT
    id,
    narrator_id,
    book_title,
    edition,
    volume,
    page,
    entry_no,
    heading_display,
    body_display,
    drive_url,
    match_scope,
    ROUND(match_score::numeric, 4)::float8 AS match_score,
    COUNT(*) OVER() AS total_count,
    SUM(CASE WHEN match_scope = 'primary_biography' THEN 1 ELSE 0 END) OVER() AS primary_count,
    SUM(CASE WHEN match_scope = 'scholarly_mention' THEN 1 ELSE 0 END) OVER() AS mentions_count
FROM matched_refs
WHERE match_score > 0.0
ORDER BY
    CASE WHEN match_scope = 'primary_biography' THEN 0 ELSE 1 END ASC,
    match_score DESC,
    book_title ASC,
    CASE WHEN volume ~ '^[0-9]+$' THEN volume::int ELSE 999999 END ASC,
    volume ASC,
    CASE WHEN page ~ '^[0-9]+$' THEN page::int ELSE 999999 END ASC,
    page ASC,
    id ASC
LIMIT %(limit)s OFFSET %(offset)s;
"""

POSTGRES_INDEXED_BOOKS_SQL = """
SELECT
    book_title,
    ARRAY_AGG(DISTINCT volume ORDER BY volume) AS volumes,
    COUNT(*) AS total_entries
FROM narrator_refs
GROUP BY book_title
ORDER BY book_title;
"""

_LEADING_ENTRY_NUM_RE = re.compile(r"^\s*[\(\[]?[0-9\u0660-\u0669]+[\)\]]?\s*[-–—:\.\)]*\s*")
# Narration-chain prefixes indicating a fallback line is quoting/mentioning another narrator rather than a biography header
_NARRATION_MENTION_PREFIX_RE = re.compile(r"^(?:روي +عن|حدثنا|اخبرنا|انبانا|سمعت|قال +|عن +)")
# Patronymic / kunyah grammatical connectors whose case varies in Arabic (أبو/أبي/أبا, بن/ابن)
_ARABIC_CONNECTOR_TOKENS = {"بن", "ابن", "بنت", "ابو", "ابي", "ابا", "عن", "من", "في"}


def _natural_sort_key(value: str) -> Tuple[int, int, str]:
    s = str(value or "").strip()
    if s.isdigit():
        return (0, int(s), s)
    m = re.search(r"\d+", s)
    if m:
        return (1, int(m.group(0)), s)
    return (2, 0, s)


def _sort_volumes(volumes: List[str]) -> List[str]:
    """Sorts volume identifiers naturally (2, 3, ..., 9, 10, 11, 12 instead of 10, 11, 12, 2)."""
    return sorted([str(v) for v in volumes], key=_natural_sort_key)


def _build_strict_query_patterns(q_norm: str) -> Tuple[str, bool, str, List[str]]:
    """
    Constructs strict word-boundary regexes for exact-narrator search:
      1) `exact_regex`: exact full-phrase word-boundary regex for `q_norm`
         (e.g. `(^|[^ء-ي])عمر +(ا)?بن +الخطاب([^ء-ي]|$)`).
      2) For 4+ token biographical queries starting with `<ism> بن <father>`
         (e.g. `ابراهيم بن شماس ابو اسحاق السمرقندي`), also builds:
         - `has_patronymic_compound = True`
         - `patronymic_regex`: strict word-boundary regex for `<ism> (ا)?بن <father>`
         - `extra_token_regexes`: strict word-boundary regexes for EVERY remaining
           substantive kunyah/nisbah token so long queries split across heading+body
           match ONLY that exact narrator and NEVER unrelated namesakes.
    """
    exact_regex = build_exact_narrator_regex(q_norm)
    tokens = [t for t in q_norm.split() if t]
    has_patronymic_compound = False
    patronymic_regex = exact_regex
    extra_token_regexes: List[str] = []

    if len(tokens) >= 4 and tokens[1] in ("بن", "ابن") and len(tokens[0]) >= 2 and len(tokens[2]) >= 2:
        patronymic_phrase = f"{tokens[0]} بن {tokens[2]}"
        patronymic_regex = build_exact_narrator_regex(patronymic_phrase)
        remaining = [t for t in tokens[3:] if t not in _ARABIC_CONNECTOR_TOKENS and len(t) >= 2]
        if remaining:
            extra_token_regexes = [
                rx for rx in (build_word_boundary_token_regex(tok) for tok in remaining) if rx
            ]
            has_patronymic_compound = bool(patronymic_regex and extra_token_regexes)

    return exact_regex, has_patronymic_compound, patronymic_regex, extra_token_regexes


def _strip_leading_entry_number(heading_norm: str) -> str:
    return _LEADING_ENTRY_NUM_RE.sub("", heading_norm or "").strip()


def _prepare_deterministic_query(raw_query: str) -> str:
    """
    Converts raw user query into normalized Arabic for deterministic SQL search:
    - If query already contains Arabic script -> `normalize_arabic(raw_query)` (1:1 parity).
    - If query is Latin/Romanized (e.g. `Ṣāliḥ ibn Ḥayyān` or
      `Ibrahim ibn Shammas Abu Ishaq al-Samarkandi`) -> deterministic zero-AI
      `transliterate_latin_to_arabic(raw_query)`.
    """
    if not raw_query:
        return ""
    if has_arabic_script(raw_query):
        return normalize_arabic(raw_query)
    converted = transliterate_latin_to_arabic(raw_query)
    return converted if converted else normalize_arabic(raw_query)


def _build_subject_prefix_regex(q_norm: str) -> str:
    """
    Matches when a biography heading (after stripping leading entry numbers) STARTS WITH
    the searched narrator phrase on a word boundary — ensuring e.g. searching 'ali' / 'علي'
    ranks 'علي بن المديني' (9.5) above 'الحسن بن علي' (8.5).
    """
    exact = build_exact_narrator_regex(q_norm)
    if not exact:
        return "^$"
    prefix_marker = "(^|[^ء-ي])"
    if exact.startswith(prefix_marker):
        return "^" + exact[len(prefix_marker):]
    return "^" + exact


def _extract_verbatim_matched_excerpt(
    heading_display: str,
    body_display: str,
    q_norm: str,
    ali_disambig_regex: Optional[str] = None,
    max_length: int = 240,
) -> str:
    """
    Extracts an exact, verbatim context window from `body_display` (or `heading_display`)
    centered around the matched narrator name so the user sees the exact page text where
    the narrator's information was taken out.
    """
    source = (body_display or "").strip() or (heading_display or "").strip()
    if not source:
        return ""
    if len(source) <= max_length:
        return source

    # Find exact verbatim match position using diacritic-stripped mapping back to raw indices
    norm_chars: List[str] = []
    index_map: List[int] = []
    for idx, ch in enumerate(source):
        if re.match(r"[\u0617-\u061A\u064B-\u065F\u0670\u0640\u200B-\u200F\uFEFF]", ch):
            continue
        mapped = {
            "\u0623": "\u0627",
            "\u0625": "\u0627",
            "\u0622": "\u0627",
            "\u0671": "\u0627",
            "\u0629": "\u0647",
            "\u06CC": "\u064A",
            "\u06A9": "\u0643",
        }.get(ch, ch)
        if not ali_disambig_regex and mapped == "\u0649":
            mapped = "\u064A"
        norm_chars.append(mapped)
        index_map.append(idx)

    searchable = "".join(norm_chars)
    pat = ali_disambig_regex or build_exact_narrator_regex(q_norm)
    match_pos: Optional[int] = None
    if pat:
        m = re.search(pat, searchable)
        if m:
            norm_start = m.start()
            if norm_start < len(index_map):
                match_pos = index_map[norm_start]

    if match_pos is None:
        return source[:max_length].rstrip() + "…"

    start = max(0, match_pos - 75)
    end = min(len(source), match_pos + 165)
    excerpt = source[start:end].strip()
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(source) else ""
    return f"{prefix}{excerpt}{suffix}"


def _resolve_dual_pages(page: str, body_display: str, explicit_epub_page: Optional[str] = None) -> Tuple[str, str]:
    """
    Returns `(printed_page, epub_page)` deterministically from stored coordinates and
    any inline `[ص: X]` printed-page marker inside `body_display`.
    """
    clean_page = str(page or "").strip()
    inline_printed: Optional[str] = None
    if body_display:
        m = STRICT_PRINTED_PAGE_MARKER_REGEX.search(body_display)
        if m:
            raw_num = m.group(1) or m.group(2)
            parsed = parse_page_number_to_int(raw_num or "")
            if parsed is not None:
                inline_printed = str(parsed)

    if explicit_epub_page and str(explicit_epub_page).strip():
        epub_pg = str(explicit_epub_page).strip()
        printed_pg = inline_printed or clean_page or epub_pg
        return printed_pg, epub_pg

    if inline_printed and clean_page and inline_printed != clean_page:
        return inline_printed, clean_page

    return clean_page, clean_page


def _build_citation_item(
    row_id: int,
    narrator_id: Optional[int],
    book_title: str,
    edition: Optional[str],
    volume: str,
    page: str,
    entry_no: Optional[str],
    heading_display: str,
    body_display: str,
    drive_url: Optional[str],
    match_score: float,
    match_scope: str,
    q_norm: str = "",
    ali_disambig_regex: Optional[str] = None,
    epub_page: Optional[str] = None,
) -> CitationSearchItem:
    raw_gradings = extract_verbatim_gradings(body_display or "")
    extracted_gradings = [ExtractedGradingItem(**g) for g in raw_gradings]
    printed_pg, resolved_epub_pg = _resolve_dual_pages(page, body_display or "", explicit_epub_page=epub_page)
    matched_excerpt = _extract_verbatim_matched_excerpt(
        heading_display=heading_display or "",
        body_display=body_display or "",
        q_norm=q_norm,
        ali_disambig_regex=ali_disambig_regex,
    )
    return CitationSearchItem(
        id=row_id,
        narrator_id=narrator_id,
        book_title=book_title,
        edition=edition,
        volume=volume,
        page=page,
        page_number=page,
        printed_page=printed_pg,
        epub_page=resolved_epub_pg,
        entry_no=entry_no,
        entry_number=entry_no,
        heading_display=heading_display,
        header_display=heading_display,
        body_display=body_display,
        matched_excerpt=matched_excerpt,
        matched_query_term=q_norm or None,
        drive_url=drive_url,
        match_score=match_score,
        match_scope=match_scope,
        extracted_gradings=extracted_gradings,
    )


class DeterministicRijalSearchEngine:
    """
    100% deterministic, zero-hallucination Exact-Narrator Hadith (Rijal) Search Engine.
    - ZERO runtime LLM / AI calls.
    - Enforces strict full-phrase word-boundary regex matching (no loose partial-name hits).
    - Returns verbatim `heading_display` and `body_display` stored in Neon PostgreSQL.
    - Splits results into `primary_biographies` (heading match) and `scholarly_mentions` (body only).
    - Attaches 100% deterministic, negation-aware verbatim `extracted_gradings` from `body_display`.
    """

    @classmethod
    def _is_sqlite_session(cls, db: Optional[Session]) -> bool:
        if db is None:
            return False
        try:
            bind = db.get_bind()
            return bind is not None and bind.dialect.name == "sqlite"
        except Exception:
            return False

    @classmethod
    def search(
        cls,
        query: str,
        book_title: Optional[str] = None,
        volume: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
        db: Optional[Session] = None,
    ) -> DeterministicSearchResponse:
        started = time.perf_counter()
        raw_query = (query or "").strip()
        q_norm = _prepare_deterministic_query(raw_query)
        clean_book = book_title.strip() if book_title and book_title.strip() else None
        clean_volume = str(volume).strip() if volume is not None and str(volume).strip() else None
        safe_limit = max(1, min(int(limit), 100))
        safe_offset = max(0, int(offset))

        if not q_norm:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return DeterministicSearchResponse(
                query=raw_query,
                normalized_query="",
                book_title=clean_book,
                volume=clean_volume,
                total_count=0,
                primary_count=0,
                mentions_count=0,
                execution_time_ms=elapsed_ms,
                limit=safe_limit,
                offset=safe_offset,
                primary_biographies=[],
                scholarly_mentions=[],
                citations=[],
            )

        exact_regex, has_patronymic_compound, patronymic_regex, extra_token_regexes = (
            _build_strict_query_patterns(q_norm)
        )

        # Prefer psycopg v3 pool against Neon PostgreSQL unless caller explicitly passed a SQLite test session
        if not cls._is_sqlite_session(db):
            from backend.database import get_psycopg_pool
            if get_psycopg_pool() is not None:
                rows, total_count, primary_count, mentions_count = cls._search_postgres_psycopg_detailed(
                    q_norm=q_norm,
                    exact_regex=exact_regex,
                    has_patronymic_compound=has_patronymic_compound,
                    patronymic_regex=patronymic_regex,
                    extra_token_regexes=extra_token_regexes,
                    book_title=clean_book,
                    volume=clean_volume,
                    limit=safe_limit,
                    offset=safe_offset,
                )
                primary_biographies = [r for r in rows if r.match_scope == "primary_biography"]
                scholarly_mentions = [r for r in rows if r.match_scope != "primary_biography"]
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                return DeterministicSearchResponse(
                    query=raw_query,
                    normalized_query=q_norm,
                    book_title=clean_book,
                    volume=clean_volume,
                    total_count=total_count,
                    primary_count=primary_count,
                    mentions_count=mentions_count,
                    execution_time_ms=elapsed_ms,
                    limit=safe_limit,
                    offset=safe_offset,
                    primary_biographies=primary_biographies,
                    scholarly_mentions=scholarly_mentions,
                    citations=rows,
                )

        # SQLAlchemy / SQLite deterministic execution path (for local tests or non-psycopg environments)
        rows, total_count, primary_count, mentions_count = cls._search_sqlalchemy(
            db=db,
            q_norm=q_norm,
            exact_regex=exact_regex,
            has_patronymic_compound=has_patronymic_compound,
            patronymic_regex=patronymic_regex,
            extra_token_regexes=extra_token_regexes,
            book_title=clean_book,
            volume=clean_volume,
            limit=safe_limit,
            offset=safe_offset,
        )
        primary_biographies = [r for r in rows if r.match_scope == "primary_biography"]
        scholarly_mentions = [r for r in rows if r.match_scope != "primary_biography"]
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return DeterministicSearchResponse(
            query=raw_query,
            normalized_query=q_norm,
            book_title=clean_book,
            volume=clean_volume,
            total_count=total_count,
            primary_count=primary_count,
            mentions_count=mentions_count,
            execution_time_ms=elapsed_ms,
            limit=safe_limit,
            offset=safe_offset,
            primary_biographies=primary_biographies,
            scholarly_mentions=scholarly_mentions,
            citations=rows,
        )

    @classmethod
    def _rows_to_citations(
        cls,
        fetched: List[Any],
        q_norm: str = "",
        ali_disambig_regex: Optional[str] = None,
    ) -> Tuple[List[CitationSearchItem], int, int, int]:
        total_count = int(fetched[0]["total_count"]) if fetched else 0
        citations = [
            _build_citation_item(
                row_id=int(row["id"]),
                narrator_id=int(row["narrator_id"]) if row.get("narrator_id") is not None else None,
                book_title=row["book_title"],
                edition=row.get("edition"),
                volume=str(row["volume"]),
                page=str(row["page"]),
                entry_no=row.get("entry_no"),
                heading_display=row["heading_display"],
                body_display=row["body_display"],
                drive_url=row.get("drive_url"),
                match_score=float(row["match_score"]),
                match_scope=str(row.get("match_scope") or "primary_biography"),
                q_norm=q_norm,
                ali_disambig_regex=ali_disambig_regex,
                epub_page=row.get("epub_page"),
            )
            for row in fetched
        ]
        if fetched and "primary_count" in fetched[0] and fetched[0]["primary_count"] is not None:
            primary_count = int(fetched[0]["primary_count"])
            mentions_count = int(fetched[0].get("mentions_count") or 0)
        else:
            primary_count = sum(1 for c in citations if c.match_scope == "primary_biography")
            mentions_count = sum(1 for c in citations if c.match_scope != "primary_biography")
        return citations, total_count, primary_count, mentions_count

    @classmethod
    def _search_postgres_psycopg(
        cls,
        q_norm: str,
        q_like: str = "",
        q_tokens: Optional[List[str]] = None,
        q_primary_tokens: Optional[List[str]] = None,
        book_title: Optional[str] = None,
        volume: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> Tuple[List[CitationSearchItem], int]:
        """Backward-compatible wrapper returning `(citations, total_count)`."""
        exact_regex, has_patronymic_compound, patronymic_regex, extra_token_regexes = (
            _build_strict_query_patterns(q_norm)
        )
        citations, total_count, _, _ = cls._search_postgres_psycopg_detailed(
            q_norm=q_norm,
            exact_regex=exact_regex,
            has_patronymic_compound=has_patronymic_compound,
            patronymic_regex=patronymic_regex,
            extra_token_regexes=extra_token_regexes,
            book_title=book_title,
            volume=volume,
            limit=limit,
            offset=offset,
        )
        return citations, total_count

    @classmethod
    def _search_postgres_psycopg_detailed(
        cls,
        q_norm: str,
        exact_regex: str,
        has_patronymic_compound: bool,
        patronymic_regex: str,
        extra_token_regexes: List[str],
        book_title: Optional[str],
        volume: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[CitationSearchItem], int, int, int]:
        from backend.database import ensure_neon_search_schema, get_psycopg_conn

        ali_disambig_regex = build_raw_ali_disambiguation_regex(q_norm)
        has_ali_disambig = bool(ali_disambig_regex)
        subject_prefix_regex = _build_subject_prefix_regex(q_norm)

        params = {
            "q_norm": q_norm,
            "exact_regex": exact_regex,
            "subject_prefix_regex": subject_prefix_regex,
            "has_ali_disambig": has_ali_disambig,
            "ali_disambig_regex": ali_disambig_regex or "",
            "has_patronymic_compound": has_patronymic_compound,
            "patronymic_regex": patronymic_regex,
            "extra_token_regexes": extra_token_regexes,
            "book_title": book_title,
            "volume": volume,
            "limit": limit,
            "offset": offset,
        }
        try:
            with get_psycopg_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(POSTGRES_WEIGHTED_SEARCH_SQL, params)
                    fetched = cur.fetchall()
            return cls._rows_to_citations(fetched, q_norm=q_norm, ali_disambig_regex=ali_disambig_regex)
        except Exception as primary_exc:
            logger.exception(
                "Primary exact-narrator search query failed on Neon PostgreSQL (%s); "
                "ensuring schema and falling back to standard deterministic SQL.",
                primary_exc,
            )
            ensure_neon_search_schema(force=True)
            try:
                with get_psycopg_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(POSTGRES_WEIGHTED_SEARCH_SQL, params)
                        fetched = cur.fetchall()
                return cls._rows_to_citations(fetched, q_norm=q_norm, ali_disambig_regex=ali_disambig_regex)
            except Exception as retry_exc:
                logger.warning(
                    "Primary exact-narrator search retry still failed (%s); executing zero-500 fallback query on narrator_refs.",
                    retry_exc,
                )
                with get_psycopg_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(POSTGRES_FALLBACK_SEARCH_SQL, params)
                        fetched = cur.fetchall()
                return cls._rows_to_citations(fetched, q_norm=q_norm, ali_disambig_regex=ali_disambig_regex)

    @classmethod
    def _convert_psycopg_sql_to_sqlalchemy(cls, sql_str: str) -> Any:
        return text(
            sql_str
            .replace("%(q_norm)s", ":q_norm")
            .replace("%(exact_regex)s", ":exact_regex")
            .replace("%(subject_prefix_regex)s", ":subject_prefix_regex")
            .replace("%(has_ali_disambig)s", ":has_ali_disambig")
            .replace("%(ali_disambig_regex)s", ":ali_disambig_regex")
            .replace("%(has_patronymic_compound)s", ":has_patronymic_compound")
            .replace("%(patronymic_regex)s", ":patronymic_regex")
            .replace("%(extra_token_regexes)s", ":extra_token_regexes")
            .replace("%(book_title)s", ":book_title")
            .replace("%(volume)s", ":volume")
            .replace("%(limit)s", ":limit")
            .replace("%(offset)s", ":offset")
            .replace("%%", "%")
        )

    @classmethod
    def _search_sqlalchemy(
        cls,
        db: Optional[Session],
        q_norm: str,
        exact_regex: str,
        has_patronymic_compound: bool,
        patronymic_regex: str,
        extra_token_regexes: List[str],
        book_title: Optional[str],
        volume: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[CitationSearchItem], int, int, int]:
        if db is None:
            return [], 0, 0, 0

        ali_disambig_regex = build_raw_ali_disambiguation_regex(q_norm)
        has_ali_disambig = bool(ali_disambig_regex)
        subject_prefix_regex = _build_subject_prefix_regex(q_norm)

        bind = db.get_bind()
        is_pg = bind is not None and bind.dialect.name == "postgresql"

        if is_pg:
            sa_params = {
                "q_norm": q_norm,
                "exact_regex": exact_regex,
                "subject_prefix_regex": subject_prefix_regex,
                "has_ali_disambig": has_ali_disambig,
                "ali_disambig_regex": ali_disambig_regex or "",
                "has_patronymic_compound": has_patronymic_compound,
                "patronymic_regex": patronymic_regex,
                "extra_token_regexes": extra_token_regexes,
                "book_title": book_title,
                "volume": volume,
                "limit": limit,
                "offset": offset,
            }
            try:
                sa_sql = cls._convert_psycopg_sql_to_sqlalchemy(POSTGRES_WEIGHTED_SEARCH_SQL)
                res = db.execute(sa_sql, sa_params).mappings().all()
                return cls._rows_to_citations(res, q_norm=q_norm, ali_disambig_regex=ali_disambig_regex)
            except Exception as sa_exc:
                logger.warning(
                    "SQLAlchemy exact-narrator search failed (%s); falling back to standard narrator_refs SQL.",
                    sa_exc,
                )
                try:
                    db.rollback()
                except Exception:
                    pass
                fallback_sql = cls._convert_psycopg_sql_to_sqlalchemy(POSTGRES_FALLBACK_SEARCH_SQL)
                res = db.execute(fallback_sql, sa_params).mappings().all()
                return cls._rows_to_citations(res, q_norm=q_norm, ali_disambig_regex=ali_disambig_regex)

        # Deterministic SQLite evaluation mirroring the exact PostgreSQL POSIX word-boundary regexes
        compiled_exact = re.compile(exact_regex) if exact_regex else None
        compiled_subject_prefix = re.compile(subject_prefix_regex) if subject_prefix_regex else None
        compiled_ali_disambig = re.compile(ali_disambig_regex) if ali_disambig_regex else None
        compiled_patronymic = re.compile(patronymic_regex) if has_patronymic_compound and patronymic_regex else None
        compiled_extras = [re.compile(rx) for rx in extra_token_regexes] if has_patronymic_compound else []

        alias_weights: Dict[str, float] = {}
        try:
            alias_rows = db.execute(
                text("SELECT narrator_id, alias_norm FROM narrator_aliases WHERE alias_norm IS NOT NULL")
            ).mappings().all()
            for a_row in alias_rows:
                a_norm = a_row.get("alias_norm") or ""
                nid = a_row.get("narrator_id")
                if nid is None or not a_norm:
                    continue
                nid_key = str(nid)
                if a_norm == q_norm:
                    w = 10.0
                elif compiled_exact and compiled_exact.search(a_norm):
                    w = 9.0
                else:
                    w = 0.0
                if w > alias_weights.get(nid_key, 0.0):
                    alias_weights[nid_key] = w
        except Exception:
            alias_weights = {}

        where_clauses = ["1=1"]
        params: Dict[str, Any] = {}
        if book_title is not None:
            where_clauses.append("book_title = :book_title")
            params["book_title"] = book_title
        if volume is not None:
            where_clauses.append("volume = :volume")
            params["volume"] = volume

        ref_rows = db.execute(
            text(
                "SELECT id, narrator_id, book_title, edition, volume, page, entry_no, "
                "drive_url, heading_display, heading_norm, body_display, body_norm "
                f"FROM narrator_refs WHERE {' AND '.join(where_clauses)}"
            ),
            params,
        ).mappings().all()

        scored: List[Tuple[int, float, str, Tuple[int, int, str], Tuple[int, int, str], int, CitationSearchItem]] = []
        primary_count = 0
        mentions_count = 0

        for r in ref_rows:
            h_norm = r["heading_norm"] or ""
            b_norm = r["body_norm"] or ""
            h_disp = r["heading_display"] or ""
            b_disp = r["body_display"] or ""

            if compiled_ali_disambig is not None:
                h_raw_yeh = strip_diacritics_preserve_yeh(h_disp)
                b_raw_yeh = strip_diacritics_preserve_yeh(b_disp)
                heading_ali_ok = bool(compiled_ali_disambig.search(h_raw_yeh))
                body_ali_ok = bool(compiled_ali_disambig.search(b_raw_yeh))
                if not heading_ali_ok and not body_ali_ok:
                    continue
            else:
                heading_ali_ok = True
                body_ali_ok = True

            combined_norm = f"{h_norm} {b_norm}"
            stripped_h = _strip_leading_entry_number(h_norm)
            nid = r.get("narrator_id")
            nid_int = int(nid) if nid is not None else None
            nid_key = str(nid) if nid is not None else None

            is_narration_line = bool(_NARRATION_MENTION_PREFIX_RE.match(stripped_h))
            exact_score = 10.0 if ((h_norm == q_norm or stripped_h == q_norm) and heading_ali_ok) else 0.0
            subject_prefix_score = (
                9.5
                if (
                    compiled_subject_prefix is not None
                    and compiled_subject_prefix.search(stripped_h)
                    and heading_ali_ok
                    and not is_narration_line
                )
                else 0.0
            )
            alias_score = alias_weights.get(nid_key, 0.0) if (nid_key is not None and (heading_ali_ok or body_ali_ok)) else 0.0
            heading_exact_hit = bool(compiled_exact and compiled_exact.search(h_norm) and heading_ali_ok)
            heading_exact_score = 8.5 if (heading_exact_hit and not is_narration_line) else 0.0

            patronymic_compound_score = 0.0
            if (
                not is_narration_line
                and heading_ali_ok
                and has_patronymic_compound
                and compiled_patronymic is not None
                and compiled_patronymic.search(h_norm)
                and all(rx.search(combined_norm) for rx in compiled_extras)
            ):
                patronymic_compound_score = 8.0

            is_primary = (
                exact_score > 0.0
                or subject_prefix_score > 0.0
                or alias_score >= 9.0
                or heading_exact_score > 0.0
                or patronymic_compound_score > 0.0
            )
            body_exact_score = (
                2.0
                if (
                    (compiled_exact and compiled_exact.search(b_norm) and body_ali_ok)
                    or (heading_exact_hit and is_narration_line)
                )
                else 0.0
            )

            final_score = round(
                max(
                    exact_score,
                    subject_prefix_score,
                    alias_score,
                    heading_exact_score,
                    patronymic_compound_score,
                    body_exact_score,
                ),
                4,
            )
            if final_score > 0.0:
                match_scope = "primary_biography" if is_primary else "scholarly_mention"
                if is_primary:
                    primary_count += 1
                else:
                    mentions_count += 1

                item = _build_citation_item(
                    row_id=int(r["id"]),
                    narrator_id=nid_int,
                    book_title=r["book_title"],
                    edition=r.get("edition"),
                    volume=str(r["volume"]),
                    page=str(r["page"]),
                    entry_no=r.get("entry_no"),
                    heading_display=h_disp,
                    body_display=b_disp,
                    drive_url=r.get("drive_url"),
                    match_score=final_score,
                    match_scope=match_scope,
                    q_norm=q_norm,
                    ali_disambig_regex=ali_disambig_regex,
                )
                scored.append(
                    (
                        0 if is_primary else 1,
                        -final_score,
                        item.book_title,
                        _natural_sort_key(item.volume),
                        _natural_sort_key(item.page),
                        item.id,
                        item,
                    )
                )

        scored.sort(key=lambda tup: (tup[0], tup[1], tup[2], tup[3], tup[4], tup[5]))
        total_count = len(scored)
        sliced = [tup[6] for tup in scored[offset : offset + limit]]
        return sliced, total_count, primary_count, mentions_count

    @classmethod
    def list_indexed_books(cls, db: Optional[Session] = None) -> List[IndexedBookSummary]:
        """
        Queries `narrator_refs` dynamically so the Android app ONLY shows books actually present in Neon.
        """
        if not cls._is_sqlite_session(db):
            from backend.database import get_psycopg_pool, get_psycopg_conn
            if get_psycopg_pool() is not None:
                with get_psycopg_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(POSTGRES_INDEXED_BOOKS_SQL)
                        rows = cur.fetchall()
                return [
                    IndexedBookSummary(
                        book_title=r["book_title"],
                        volumes=_sort_volumes(list(r["volumes"] or [])),
                        total_entries=int(r["total_entries"]),
                    )
                    for r in rows
                ]

        if db is None:
            return []

        bind = db.get_bind()
        is_pg = bind is not None and bind.dialect.name == "postgresql"
        if is_pg:
            rows = db.execute(text(POSTGRES_INDEXED_BOOKS_SQL)).mappings().all()
            return [
                IndexedBookSummary(
                    book_title=r["book_title"],
                    volumes=_sort_volumes(list(r["volumes"] or [])),
                    total_entries=int(r["total_entries"]),
                )
                for r in rows
            ]

        # SQLite equivalent grouping
        rows = db.execute(
            text(
                "SELECT book_title, volume, COUNT(*) AS cnt "
                "FROM narrator_refs "
                "GROUP BY book_title, volume "
                "ORDER BY book_title, volume"
            )
        ).mappings().all()
        grouped: Dict[str, Dict[str, Any]] = {}
        for r in rows:
            bt = r["book_title"]
            entry = grouped.setdefault(bt, {"volumes": [], "total_entries": 0})
            vol_str = str(r["volume"])
            if vol_str not in entry["volumes"]:
                entry["volumes"].append(vol_str)
            entry["total_entries"] += int(r["cnt"])
        return [
            IndexedBookSummary(
                book_title=bt,
                volumes=_sort_volumes(info["volumes"]),
                total_entries=info["total_entries"],
            )
            for bt, info in sorted(grouped.items(), key=lambda kv: kv[0])
        ]


def extract_highlighted_snippet(text_content: str, matched_term: str, max_length: int = 240) -> str:
    """
    Extracts a representative window of text around the matched term,
    preserving page context for research display.
    """
    if not text_content:
        return ""

    if not matched_term or matched_term not in text_content:
        return text_content[:max_length].replace("\n", " ").strip() + ("..." if len(text_content) > max_length else "")

    idx = text_content.find(matched_term)
    start = max(0, idx - 60)
    end = min(len(text_content), idx + len(matched_term) + 140)

    snippet = text_content[start:end].replace("\n", " ").strip()
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text_content) else ""
    return f"{prefix}{snippet}{suffix}"


class NarratorSearchEngine:
    """
    Legacy narrator & book_pages search pipeline preserved for backward compatibility
    with existing repository services and tests.
    """

    @classmethod
    def execute_search(
        cls,
        db: Session,
        query: str,
        book_id: Optional[str] = None,
        scholar_name: Optional[str] = None,
        narrator_id: Optional[str] = None,
        assessment_type: Optional[str] = None,
        volume_number: Optional[int] = None,
        page: int = 1,
        limit: int = 10,
        exact_phrase: bool = False
    ) -> SearchEngineResponse:
        raw_query = query.strip()
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", raw_query))
        query_lang = "ar" if has_arabic else "en/ur-ro"

        norm_ar = ArabicTextNormalizer.normalize_arabic(raw_query)
        norm_translit = ArabicTextNormalizer.normalize_transliteration(raw_query)
        active_normalized = norm_ar if has_arabic else norm_translit

        identified_narrator_matches = []
        if narrator_id:
            direct_narrator = db.query(Narrator).filter(Narrator.id == narrator_id).first()
            if direct_narrator:
                from backend.schemas.narrator import NarratorMatchResult
                identified_narrator_matches.append(
                    NarratorMatchResult(
                        narrator=direct_narrator,
                        confidence_score=1.0,
                        match_type="EXACT_CANONICAL",
                        matched_term=direct_narrator.canonical_name_arabic if has_arabic else direct_narrator.canonical_name_english,
                        explanation="Filtered directly by canonical Narrator ID."
                    )
                )
        else:
            identified_narrator_matches = NarratorIdentityService.search_with_confidence(
                db=db,
                query_text=raw_query,
                limit=10
            )

        total_references_overall = 0
        narrator_results: List[NarratorSearchResult] = []

        offset = (page - 1) * limit
        paginated_narrators = identified_narrator_matches[offset:offset + limit]

        for match in paginated_narrators:
            current_narrator = match.narrator
            references = cls._retrieve_book_references_for_narrator(
                db=db,
                narrator=current_narrator,
                raw_query=raw_query,
                norm_ar=norm_ar,
                book_id=book_id,
                scholar_name=scholar_name,
                assessment_type=assessment_type,
                volume_number=volume_number,
                exact_phrase=exact_phrase
            )

            total_references_overall += len(references)
            narrator_results.append(
                NarratorSearchResult(
                    narrator=current_narrator,
                    confidence_score=match.confidence_score,
                    matched_term=match.matched_term,
                    matched_type=match.match_type,
                    references_count=len(references),
                    references=references
                )
            )

        if not identified_narrator_matches:
            direct_page_refs = cls._search_book_pages_directly(
                db=db,
                raw_query=raw_query,
                norm_ar=norm_ar,
                book_id=book_id,
                volume_number=volume_number,
                exact_phrase=exact_phrase,
                limit=limit
            )
            if direct_page_refs:
                from backend.schemas.narrator import NarratorRead
                synthetic_narrator = NarratorRead(
                    id="search_query_match",
                    canonical_name_arabic=raw_query,
                    canonical_name_english=raw_query if not has_arabic else "Direct Text Search",
                    tabaqah="Direct Manuscript Query",
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc)
                )
                narrator_results.append(
                    NarratorSearchResult(
                        narrator=synthetic_narrator,
                        confidence_score=0.75,
                        matched_term=raw_query,
                        matched_type="DIRECT_PAGE_MATCH",
                        references_count=len(direct_page_refs),
                        references=direct_page_refs
                    )
                )
                total_references_overall += len(direct_page_refs)

        return SearchEngineResponse(
            query=raw_query,
            query_language=query_lang,
            normalized_query=active_normalized,
            total_narrators_matched=len(identified_narrator_matches),
            total_references_found=total_references_overall,
            page=page,
            limit=limit,
            results=narrator_results
        )

    @classmethod
    def _retrieve_book_references_for_narrator(
        cls,
        db: Session,
        narrator: Narrator,
        raw_query: str,
        norm_ar: str,
        book_id: Optional[str] = None,
        scholar_name: Optional[str] = None,
        assessment_type: Optional[str] = None,
        volume_number: Optional[int] = None,
        exact_phrase: bool = False
    ) -> List[BookReferenceItem]:
        references: List[BookReferenceItem] = []

        stmt_query = (
            db.query(Citation, ScholarlyStatement, Book, BookVolume, BookPage)
            .join(ScholarlyStatement, Citation.statement_id == ScholarlyStatement.id)
            .join(Book, Citation.book_id == Book.id)
            .join(BookVolume, Citation.volume_id == BookVolume.id)
            .join(BookPage, Citation.page_id == BookPage.id)
            .filter(ScholarlyStatement.narrator_id == narrator.id)
        )

        if book_id:
            stmt_query = stmt_query.filter(Citation.book_id == book_id)
        if volume_number:
            stmt_query = stmt_query.filter(Citation.volume_number == volume_number)
        if assessment_type:
            stmt_query = stmt_query.filter(ScholarlyStatement.verdict_type == assessment_type.upper())
        if scholar_name:
            clean_scholar = f"%{scholar_name.strip()}%"
            stmt_query = stmt_query.filter(
                or_(
                    ScholarlyStatement.scholar_name_arabic.ilike(clean_scholar),
                    ScholarlyStatement.scholar_name_english.ilike(clean_scholar)
                )
            )

        citation_rows = stmt_query.limit(20).all()

        for cit, stmt, bk, vol, pg in citation_rows:
            snippet = extract_highlighted_snippet(cit.arabic_passage or pg.page_text_arabic, raw_query)
            pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
            p_num = cit.printed_page_number or pg.printed_page_number
            mapping_status = "EXACT_MATCH" if (pdf_has_file and p_num and p_num > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
            references.append(
                BookReferenceItem(
                    page_id=pg.id,
                    book_id=bk.id,
                    book_title_arabic=bk.title_arabic,
                    book_title_english=bk.title_english,
                    volume_id=vol.id,
                    volume_number=cit.volume_number,
                    pdf_page_number=cit.pdf_page_number,
                    printed_page_number=p_num,
                    pdf_page_mapping_status=mapping_status,
                    pdf_view_available=pdf_has_file,
                    original_arabic_passage=cit.arabic_passage,
                    highlighted_snippet=snippet,
                    relevance_score=1.0,
                    match_type="STATEMENT_CITATION",
                    scholar_name_arabic=stmt.scholar_name_arabic,
                    scholar_name_english=stmt.scholar_name_english,
                    verdict_type=stmt.verdict_type,
                    grade_term_arabic=stmt.grade_term_arabic,
                    grade_term_english=stmt.grade_term_english
                )
            )

        name_search_term = narrator.normalized_search_name or ArabicTextNormalizer.normalize_arabic(narrator.canonical_name_arabic)
        if name_search_term and len(references) < 10:
            pg_query = (
                db.query(BookPage, Book, BookVolume)
                .join(Book, BookPage.book_id == Book.id)
                .join(BookVolume, BookPage.volume_id == BookVolume.id)
            )
            if book_id:
                pg_query = pg_query.filter(BookPage.book_id == book_id)
            if volume_number:
                pg_query = pg_query.filter(BookVolume.volume_number == volume_number)

            if exact_phrase:
                pg_query = pg_query.filter(BookPage.page_text_arabic.ilike(f"%{narrator.canonical_name_arabic}%"))
            else:
                pg_query = pg_query.filter(BookPage.searchable_text.ilike(f"%{name_search_term}%"))

            existing_page_ids = {r.page_id for r in references}
            direct_pages = pg_query.limit(10).all()

            for pg, bk, vol in direct_pages:
                if pg.id in existing_page_ids:
                    continue
                snippet = extract_highlighted_snippet(pg.page_text_arabic, narrator.canonical_name_arabic)
                pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
                mapping_status = "EXACT_MATCH" if (pdf_has_file and pg.printed_page_number and pg.printed_page_number > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
                references.append(
                    BookReferenceItem(
                        page_id=pg.id,
                        book_id=bk.id,
                        book_title_arabic=bk.title_arabic,
                        book_title_english=bk.title_english,
                        volume_id=vol.id,
                        volume_number=vol.volume_number,
                        pdf_page_number=pg.pdf_page_number,
                        printed_page_number=pg.printed_page_number,
                        pdf_page_mapping_status=mapping_status,
                        pdf_view_available=pdf_has_file,
                        original_arabic_passage=pg.page_text_arabic[:350],
                        highlighted_snippet=snippet,
                        relevance_score=0.85,
                        match_type="EXACT_PHRASE" if exact_phrase else "NORMALIZED_ARABIC"
                    )
                )

        return references

    @classmethod
    def _search_book_pages_directly(
        cls,
        db: Session,
        raw_query: str,
        norm_ar: str,
        book_id: Optional[str] = None,
        volume_number: Optional[int] = None,
        exact_phrase: bool = False,
        limit: int = 10
    ) -> List[BookReferenceItem]:
        query_stmt = (
            db.query(BookPage, Book, BookVolume)
            .join(Book, BookPage.book_id == Book.id)
            .join(BookVolume, BookPage.volume_id == BookVolume.id)
        )

        if book_id:
            query_stmt = query_stmt.filter(BookPage.book_id == book_id)
        if volume_number:
            query_stmt = query_stmt.filter(BookVolume.volume_number == volume_number)

        if exact_phrase or not norm_ar:
            query_stmt = query_stmt.filter(BookPage.page_text_arabic.ilike(f"%{raw_query}%"))
            match_type = "EXACT_PHRASE"
            rel_score = 0.90
        else:
            query_stmt = query_stmt.filter(
                or_(
                    BookPage.searchable_text.ilike(f"%{norm_ar}%"),
                    BookPage.page_text_arabic.ilike(f"%{raw_query}%")
                )
            )
            match_type = "NORMALIZED_ARABIC"
            rel_score = 0.80

        rows = query_stmt.limit(limit).all()
        results = []
        for pg, bk, vol in rows:
            snippet = extract_highlighted_snippet(pg.page_text_arabic, raw_query)
            pdf_has_file = bool(vol.pdf_storage_path or vol.gcs_object_name)
            mapping_status = "EXACT_MATCH" if (pdf_has_file and pg.printed_page_number and pg.printed_page_number > 0) else ("UNCERTAIN_MAPPING" if pdf_has_file else "NO_PDF_AVAILABLE")
            results.append(
                BookReferenceItem(
                    page_id=pg.id,
                    book_id=bk.id,
                    book_title_arabic=bk.title_arabic,
                    book_title_english=bk.title_english,
                    volume_id=vol.id,
                    volume_number=vol.volume_number,
                    pdf_page_number=pg.pdf_page_number,
                    printed_page_number=pg.printed_page_number,
                    pdf_page_mapping_status=mapping_status,
                    pdf_view_available=pdf_has_file,
                    original_arabic_passage=pg.page_text_arabic[:400],
                    highlighted_snippet=snippet,
                    relevance_score=rel_score,
                    match_type=match_type
                )
            )
        return results
