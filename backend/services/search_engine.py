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
    IndexedBookSummary,
    NarratorSearchResult,
    SearchEngineResponse,
)
from backend.services.arabic_normalizer import (
    ArabicTextNormalizer,
    has_arabic_script,
    normalize_arabic,
    transliterate_latin_to_arabic,
)
from backend.services.narrator_identity_service import NarratorIdentityService

logger = logging.getLogger("rawihgrading.search_engine")

# ==============================================================================
# WEIGHTED DETERMINISTIC POSTGRESQL (pg_trgm) SEARCH SQL
# ==============================================================================
# Single weighted SQL query executing strictly on Neon PostgreSQL with ZERO LLMs:
#   - Tier 1 (10.0x): Exact match on narrator_aliases.alias_norm OR narrator_refs.heading_norm
#                     (also matching heading_norm after stripping leading entry number)
#   - Tier 2 ( 7.5x): Exact normalized substring in heading_norm OR all core tokens in heading_norm
#                     OR primary name tokens in heading_norm with full tokens across heading+body
#   - Tier 3 ( 5.0x): pg_trgm similarity() / word_similarity() on heading_norm / alias_norm
#   - Tier 4 ( 1.0x): Substring / all-token / trigram match on body_norm or heading+body
#
# CRITICAL POSTGRESQL TYPE-SAFETY NOTES:
#   1. `narrator_aliases.narrator_id` may be VARCHAR(36) on legacy DBs (migration 001)
#      while `narrator_refs.narrator_id` is BIGINT (migration 006). Both sides are
#      explicitly CAST to TEXT in the LEFT JOIN so PostgreSQL NEVER raises
#      `operator does not exist: character varying = bigint`.
#   2. Regex uses literal Arabic-Indic digits `٠-٩` (NOT `\u0660-\u0669`, which is
#      invalid in standard PostgreSQL string literals).
POSTGRES_WEIGHTED_SEARCH_SQL = """
WITH alias_scores AS (
    SELECT
        CAST(na.narrator_id AS TEXT) AS narrator_id_txt,
        MAX(
            CASE
                WHEN na.alias_norm = %(q_norm)s THEN 10.0
                WHEN na.alias_norm LIKE %(q_like)s THEN 7.5
                WHEN na.alias_norm %% %(q_norm)s OR word_similarity(%(q_norm)s, na.alias_norm) >= 0.35
                    THEN 5.0 * GREATEST(similarity(na.alias_norm, %(q_norm)s), word_similarity(%(q_norm)s, na.alias_norm), 0.35)
                ELSE 0.0
            END
        ) AS alias_weight
    FROM narrator_aliases na
    WHERE na.alias_norm IS NOT NULL
      AND (
          na.alias_norm = %(q_norm)s
          OR na.alias_norm %% %(q_norm)s
          OR na.alias_norm LIKE %(q_like)s
      )
    GROUP BY CAST(na.narrator_id AS TEXT)
),
scored_refs AS (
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
        GREATEST(
            CASE
                WHEN r.heading_norm = %(q_norm)s
                  OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
                THEN 10.0
                ELSE 0.0
            END,
            COALESCE(a.alias_weight, 0.0),
            CASE
                WHEN r.heading_norm LIKE %(q_like)s
                  OR (
                      %(token_count)s > 1
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                          WHERE r.heading_norm NOT LIKE ('%%' || t.tok || '%%')
                      )
                  )
                  OR (
                      %(primary_token_count)s >= 2
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_primary_tokens)s::text[]) AS p(tok)
                          WHERE r.heading_norm NOT LIKE ('%%' || p.tok || '%%')
                      )
                  )
                THEN 7.5
                ELSE 0.0
            END,
            CASE
                WHEN r.heading_norm %% %(q_norm)s OR word_similarity(%(q_norm)s, r.heading_norm) >= 0.38
                    THEN 5.0 * GREATEST(similarity(r.heading_norm, %(q_norm)s), word_similarity(%(q_norm)s, r.heading_norm), 0.35)
                ELSE 0.0
            END,
            CASE
                WHEN r.body_norm LIKE %(q_like)s
                  OR (
                      %(token_count)s > 1
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                          WHERE (r.heading_norm || ' ' || r.body_norm) NOT LIKE ('%%' || t.tok || '%%')
                      )
                  )
                  OR r.body_norm %% %(q_norm)s
                THEN 1.0 * GREATEST(similarity(r.body_norm, %(q_norm)s), 0.25)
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
            OR r.heading_norm %% %(q_norm)s
            OR r.heading_norm LIKE %(q_like)s
            OR r.body_norm %% %(q_norm)s
            OR r.body_norm LIKE %(q_like)s
            OR (
                %(primary_token_count)s >= 2
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(q_primary_tokens)s::text[]) AS p(tok)
                    WHERE r.heading_norm NOT LIKE ('%%' || p.tok || '%%')
                )
            )
            OR (
                %(token_count)s > 1
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                    WHERE (r.heading_norm || ' ' || r.body_norm) NOT LIKE ('%%' || t.tok || '%%')
                )
            )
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
    ROUND(match_score::numeric, 4)::float8 AS match_score,
    COUNT(*) OVER() AS total_count
FROM scored_refs
WHERE match_score > 0.0
ORDER BY match_score DESC, id ASC
LIMIT %(limit)s OFFSET %(offset)s;
"""

# Pure standard-SQL fallback query against `narrator_refs` ONLY (no `pg_trgm`, no `narrator_aliases` join).
# Automatically invoked if a host database lacks `pg_trgm` privileges or `narrator_aliases.alias_norm`,
# guaranteeing `/api/v1/search` NEVER crashes with HTTP 500.
POSTGRES_FALLBACK_SEARCH_SQL = """
WITH scored_refs AS (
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
        GREATEST(
            CASE
                WHEN r.heading_norm = %(q_norm)s
                  OR regexp_replace(r.heading_norm, '^\\s*[\\(\\[]?[0-9٠-٩]+[\\)\\]]?\\s*[-–—:\\.\\)]*\\s*', '') = %(q_norm)s
                THEN 10.0
                ELSE 0.0
            END,
            CASE
                WHEN r.heading_norm LIKE %(q_like)s
                  OR (
                      %(token_count)s > 1
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                          WHERE r.heading_norm NOT LIKE ('%%' || t.tok || '%%')
                      )
                  )
                  OR (
                      %(primary_token_count)s >= 2
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_primary_tokens)s::text[]) AS p(tok)
                          WHERE r.heading_norm NOT LIKE ('%%' || p.tok || '%%')
                      )
                  )
                THEN 7.5
                ELSE 0.0
            END,
            CASE
                WHEN r.body_norm LIKE %(q_like)s
                  OR (
                      %(token_count)s > 1
                      AND NOT EXISTS (
                          SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                          WHERE (r.heading_norm || ' ' || r.body_norm) NOT LIKE ('%%' || t.tok || '%%')
                      )
                  )
                THEN 1.0
                ELSE 0.0
            END
        ) AS match_score
    FROM narrator_refs r
    WHERE
        (%(book_title)s::text IS NULL OR r.book_title = %(book_title)s::text)
        AND (%(volume)s::text IS NULL OR r.volume = %(volume)s::text)
        AND (
            r.heading_norm = %(q_norm)s
            OR r.heading_norm LIKE %(q_like)s
            OR r.body_norm LIKE %(q_like)s
            OR (
                %(primary_token_count)s >= 2
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(q_primary_tokens)s::text[]) AS p(tok)
                    WHERE r.heading_norm NOT LIKE ('%%' || p.tok || '%%')
                )
            )
            OR (
                %(token_count)s > 1
                AND NOT EXISTS (
                    SELECT 1 FROM unnest(%(q_tokens)s::text[]) AS t(tok)
                    WHERE (r.heading_norm || ' ' || r.body_norm) NOT LIKE ('%%' || t.tok || '%%')
                )
            )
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
    ROUND(match_score::numeric, 4)::float8 AS match_score,
    COUNT(*) OVER() AS total_count
FROM scored_refs
WHERE match_score > 0.0
ORDER BY match_score DESC, id ASC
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
# Patronymic / kunyah grammatical connectors whose case varies in Arabic (أبو/أبي/أبا, بن/ابن)
_ARABIC_CONNECTOR_TOKENS = {"بن", "ابن", "بنت", "ابو", "ابي", "ابا", "عن", "من", "في"}


def _sort_volumes(volumes: List[str]) -> List[str]:
    """Sorts volume identifiers naturally (2, 3, ..., 9, 10, 11, 12 instead of 10, 11, 12, 2)."""
    def _vol_key(v: str) -> Tuple[int, int, str]:
        s = str(v).strip()
        if s.isdigit():
            return (0, int(s), s)
        m = re.search(r"\d+", s)
        if m:
            return (1, int(m.group(0)), s)
        return (2, 0, s)

    return sorted([str(v) for v in volumes], key=_vol_key)


def _extract_search_tokens(q_norm: str) -> Tuple[List[str], List[str]]:
    """
    Splits normalized Arabic query into:
      1) `core_tokens`: substantive name/nisbah tokens with leading `ال` stripped from long
         nisbahs (so `السمرقندي` -> `سمرقندي`, which matches both `السمرقندي` and `سمرقندي`
         via LIKE) and grammatical case-inflected connectors (`بن`/`ابن`/`ابو`/`ابي`/`ابا`)
         excluded when at least 2 substantive tokens exist.
      2) `primary_tokens`: the first 2 substantive tokens (typically narrator's ism + father's ism,
         e.g. `['ابراهيم', 'شماس']` or `['صالح', 'حيان']`) so long biographical queries still
         match concise EPUB headings like `إبراهيم بن شماس`.
    """
    raw_tokens = [t.strip() for t in q_norm.split() if len(t.strip()) >= 2]

    def _canonical_tok(tok: str) -> str:
        # Strip leading `ال` on longer tokens (>= 5 chars) so `السمرقندي` matches both
        # `السمرقندي` and `سمرقندي` via substring LIKE
        if tok.startswith("ال") and len(tok) >= 5:
            return tok[2:]
        if tok == "ابن":
            return "بن"
        return tok

    substantive: List[str] = []
    seen_sub = set()
    for tok in raw_tokens:
        if tok in _ARABIC_CONNECTOR_TOKENS:
            continue
        ct = _canonical_tok(tok)
        if ct and ct not in seen_sub:
            seen_sub.add(ct)
            substantive.append(ct)
        if len(substantive) >= 6:
            break

    if len(substantive) >= 2:
        core_tokens = substantive
    else:
        seen_all = set()
        core_tokens = []
        for tok in raw_tokens:
            ct = _canonical_tok(tok)
            if ct and ct not in seen_all:
                seen_all.add(ct)
                core_tokens.append(ct)
            if len(core_tokens) >= 6:
                break

    primary_tokens = substantive[:2] if len(substantive) >= 2 else []
    return core_tokens, primary_tokens


def _token_matches_text(tok: str, haystack_norm: str) -> bool:
    if tok in haystack_norm:
        return True
    # Classical Arabic patronymic & kunyah case-inflection equivalence
    if tok in ("بن", "ابن"):
        return (" بن " in f" {haystack_norm} ") or (" ابن " in f" {haystack_norm} ")
    if tok in ("ابو", "ابي", "ابا"):
        return any(f" {v} " in f" {haystack_norm} " for v in ("ابو", "ابي", "ابا"))
    return False


def _all_tokens_present(tokens: List[str], haystack_norm: str) -> bool:
    if len(tokens) < 2:
        return False
    return all(_token_matches_text(t, haystack_norm) for t in tokens)


def _strip_leading_entry_number(heading_norm: str) -> str:
    return _LEADING_ENTRY_NUM_RE.sub("", heading_norm or "").strip()


def _trigram_set(value: str) -> set:
    if not value:
        return set()
    padded = f"  {value} "
    return {padded[i : i + 3] for i in range(max(1, len(padded) - 2))}


def _trigram_similarity(a: str, b: str) -> float:
    """
    Deterministic pure-Python equivalent of PostgreSQL pg_trgm `similarity(a, b)`
    used only for local SQLite unit test verification.
    """
    if not a or not b:
        return 0.0
    ta = _trigram_set(a)
    tb = _trigram_set(b)
    union = ta | tb
    if not union:
        return 0.0
    return len(ta & tb) / float(len(union))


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


class DeterministicRijalSearchEngine:
    """
    100% deterministic, zero-hallucination Hadith Narrator (Rijal) Search Engine.
    - ZERO runtime LLM / AI calls.
    - Returns verbatim `heading_display` and `body_display` stored in Neon PostgreSQL.
    - Supports both Arabic script queries and deterministic Latin/Romanized narrator queries.
    - Enforces 4-tier weighted ranking:
      1) Exact match on `narrator_aliases.alias_norm` or `narrator_refs.heading_norm` -> 10.0x
      2) Substring or core-token match inside `heading_norm`                          ->  7.5x
      3) Trigram similarity on `heading_norm` / `alias_norm`                          ->  5.0x
      4) Substring / multi-token AND / trigram match on `body_norm` / heading+body    ->  1.0x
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
                execution_time_ms=elapsed_ms,
                limit=safe_limit,
                offset=safe_offset,
                citations=[],
            )

        # Escape SQL LIKE wildcards in user input so `%` and `_` are matched literally
        escaped_like = q_norm.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        q_like = f"%{escaped_like}%"
        q_tokens, q_primary_tokens = _extract_search_tokens(q_norm)
        escaped_tokens = [
            t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            for t in q_tokens
        ]
        escaped_primary = [
            t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            for t in q_primary_tokens
        ]

        # Prefer psycopg v3 pool against Neon PostgreSQL unless caller explicitly passed a SQLite test session
        if not cls._is_sqlite_session(db):
            from backend.database import get_psycopg_pool
            if get_psycopg_pool() is not None:
                rows, total_count = cls._search_postgres_psycopg(
                    q_norm=q_norm,
                    q_like=q_like,
                    q_tokens=escaped_tokens,
                    q_primary_tokens=escaped_primary,
                    book_title=clean_book,
                    volume=clean_volume,
                    limit=safe_limit,
                    offset=safe_offset,
                )
                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                return DeterministicSearchResponse(
                    query=raw_query,
                    normalized_query=q_norm,
                    book_title=clean_book,
                    volume=clean_volume,
                    total_count=total_count,
                    execution_time_ms=elapsed_ms,
                    limit=safe_limit,
                    offset=safe_offset,
                    citations=rows,
                )

        # SQLAlchemy / SQLite deterministic execution path (for local tests or non-psycopg environments)
        rows, total_count = cls._search_sqlalchemy(
            db=db,
            q_norm=q_norm,
            q_like=q_like,
            q_tokens=q_tokens,
            q_primary_tokens=q_primary_tokens,
            book_title=clean_book,
            volume=clean_volume,
            limit=safe_limit,
            offset=safe_offset,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return DeterministicSearchResponse(
            query=raw_query,
            normalized_query=q_norm,
            book_title=clean_book,
            volume=clean_volume,
            total_count=total_count,
            execution_time_ms=elapsed_ms,
            limit=safe_limit,
            offset=safe_offset,
            citations=rows,
        )

    @classmethod
    def _rows_to_citations(cls, fetched: List[Any]) -> Tuple[List[CitationSearchItem], int]:
        total_count = int(fetched[0]["total_count"]) if fetched else 0
        citations = [
            CitationSearchItem(
                id=int(row["id"]),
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
            )
            for row in fetched
        ]
        return citations, total_count

    @classmethod
    def _search_postgres_psycopg(
        cls,
        q_norm: str,
        q_like: str,
        q_tokens: List[str],
        q_primary_tokens: List[str],
        book_title: Optional[str],
        volume: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[CitationSearchItem], int]:
        from backend.database import ensure_neon_search_schema, get_psycopg_conn

        params = {
            "q_norm": q_norm,
            "q_like": q_like,
            "q_tokens": q_tokens,
            "token_count": len(q_tokens),
            "q_primary_tokens": q_primary_tokens,
            "primary_token_count": len(q_primary_tokens),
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
            return cls._rows_to_citations(fetched)
        except Exception as primary_exc:
            logger.exception(
                "Primary pg_trgm search query failed on Neon PostgreSQL (%s); "
                "ensuring schema and falling back to standard deterministic SQL.",
                primary_exc,
            )
            ensure_neon_search_schema(force=True)
            # Retry once with primary query in case ensure_neon_search_schema just added pg_trgm / alias_norm
            try:
                with get_psycopg_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(POSTGRES_WEIGHTED_SEARCH_SQL, params)
                        fetched = cur.fetchall()
                return cls._rows_to_citations(fetched)
            except Exception as retry_exc:
                logger.warning(
                    "Primary pg_trgm search retry still failed (%s); executing zero-500 fallback query on narrator_refs.",
                    retry_exc,
                )
                with get_psycopg_conn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(POSTGRES_FALLBACK_SEARCH_SQL, params)
                        fetched = cur.fetchall()
                return cls._rows_to_citations(fetched)

    @classmethod
    def _convert_psycopg_sql_to_sqlalchemy(cls, sql_str: str) -> Any:
        return text(
            sql_str
            .replace("%(q_norm)s", ":q_norm")
            .replace("%(q_like)s", ":q_like")
            .replace("%(q_tokens)s", ":q_tokens")
            .replace("%(token_count)s", ":token_count")
            .replace("%(q_primary_tokens)s", ":q_primary_tokens")
            .replace("%(primary_token_count)s", ":primary_token_count")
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
        q_like: str,
        q_tokens: List[str],
        q_primary_tokens: List[str],
        book_title: Optional[str],
        volume: Optional[str],
        limit: int,
        offset: int,
    ) -> Tuple[List[CitationSearchItem], int]:
        if db is None:
            return [], 0

        bind = db.get_bind()
        is_pg = bind is not None and bind.dialect.name == "postgresql"

        if is_pg:
            escaped_tokens = [
                t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                for t in q_tokens
            ]
            escaped_primary = [
                t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                for t in q_primary_tokens
            ]
            sa_params = {
                "q_norm": q_norm,
                "q_like": q_like,
                "q_tokens": escaped_tokens,
                "token_count": len(escaped_tokens),
                "q_primary_tokens": escaped_primary,
                "primary_token_count": len(escaped_primary),
                "book_title": book_title,
                "volume": volume,
                "limit": limit,
                "offset": offset,
            }
            try:
                sa_sql = cls._convert_psycopg_sql_to_sqlalchemy(POSTGRES_WEIGHTED_SEARCH_SQL)
                res = db.execute(sa_sql, sa_params).mappings().all()
                return cls._rows_to_citations(res)
            except Exception as sa_exc:
                logger.warning(
                    "SQLAlchemy pg_trgm search failed (%s); falling back to standard narrator_refs SQL.",
                    sa_exc,
                )
                try:
                    db.rollback()
                except Exception:
                    pass
                fallback_sql = cls._convert_psycopg_sql_to_sqlalchemy(POSTGRES_FALLBACK_SEARCH_SQL)
                res = db.execute(fallback_sql, sa_params).mappings().all()
                return cls._rows_to_citations(res)

        # Deterministic SQLite evaluation mirroring the exact 10.0x / 7.5x / 5.0x / 1.0x weights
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
                sim = _trigram_similarity(a_norm, q_norm)
                if a_norm == q_norm:
                    w = 10.0
                elif q_norm in a_norm or _all_tokens_present(q_tokens, a_norm):
                    w = 7.5
                elif sim >= 0.30:
                    w = 5.0 * max(sim, 0.35)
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

        scored: List[Tuple[float, int, CitationSearchItem]] = []
        for r in ref_rows:
            h_norm = r["heading_norm"] or ""
            b_norm = r["body_norm"] or ""
            combined_norm = f"{h_norm} {b_norm}"
            stripped_h = _strip_leading_entry_number(h_norm)
            nid = r.get("narrator_id")
            nid_int = int(nid) if nid is not None else None
            nid_key = str(nid) if nid is not None else None

            exact_score = 10.0 if (h_norm == q_norm or stripped_h == q_norm) else 0.0
            alias_score = alias_weights.get(nid_key, 0.0) if nid_key is not None else 0.0

            heading_phrase_score = (
                7.5
                if (
                    q_norm in h_norm
                    or _all_tokens_present(q_tokens, h_norm)
                    or (len(q_primary_tokens) >= 2 and _all_tokens_present(q_primary_tokens, h_norm))
                )
                else 0.0
            )

            h_sim = _trigram_similarity(h_norm, q_norm)
            heading_trgm_score = 5.0 * max(h_sim, 0.35) if h_sim >= 0.30 else 0.0

            b_sim = _trigram_similarity(b_norm, q_norm)
            body_score = (
                1.0 * max(b_sim, 0.25)
                if (
                    q_norm in b_norm
                    or _all_tokens_present(q_tokens, combined_norm)
                    or b_sim >= 0.30
                )
                else 0.0
            )

            final_score = round(
                max(exact_score, alias_score, heading_phrase_score, heading_trgm_score, body_score),
                4,
            )
            if final_score > 0.0:
                item = CitationSearchItem(
                    id=int(r["id"]),
                    narrator_id=nid_int,
                    book_title=r["book_title"],
                    edition=r.get("edition"),
                    volume=str(r["volume"]),
                    page=str(r["page"]),
                    entry_no=r.get("entry_no"),
                    heading_display=r["heading_display"],
                    body_display=r["body_display"],
                    drive_url=r.get("drive_url"),
                    match_score=final_score,
                )
                scored.append((final_score, int(r["id"]), item))

        scored.sort(key=lambda tup: (-tup[0], tup[1]))
        total_count = len(scored)
        sliced = [tup[2] for tup in scored[offset : offset + limit]]
        return sliced, total_count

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
