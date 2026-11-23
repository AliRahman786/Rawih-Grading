#!/usr/bin/env python3
"""
Diagnostic EPUB Ingestion & Neon PostgreSQL Inspector (`etl/debug_ingestion.py`).

Parses a sample of an uploaded `.epub` file using the exact same `EpubService`
pipeline and `normalize_arabic()` logic used in production, prints:
  1. Spine files discovered vs. matched inside the EPUB zip archive
  2. Raw extracted blocks (`heading_display`, `body_display`, `page`, `entry_no`)
  3. Normalized versions (`heading_norm`, `body_norm`)
  4. Anti-Hallucination verbatim gate result (PASS / REJECT)
  5. Live Neon PostgreSQL presence check (`narrator_refs` row count, `ref_hash` lookup,
     and simulated `GET /api/v1/search` match check) when `DATABASE_URL` is configured.

Usage:
  python3 etl/debug_ingestion.py --epub path/to/book.epub --book-title "تهذيب التهذيب" --volume 1 --sample 10
  python3 etl/debug_ingestion.py --epub path/to/book.epub --query "مالك بن أنس" --check-db
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

# Ensure repo root is on sys.path when invoked from any working directory
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.services.arabic_normalizer import normalize_arabic
from backend.services.epub_service import (
    EpubService,
    collapse_whitespace,
    verify_verbatim_in_source,
)


def _check_database_presence(
    entries,
    book_title: str,
    volume: str,
    sample_query: Optional[str],
    database_url: str,
) -> None:
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError:
        print("\n[DB CHECK SKIPPED] psycopg v3 is not installed. Run: pip install 'psycopg[binary]'")
        return

    dsn = database_url.replace("postgresql+psycopg2://", "postgresql://").replace("postgres://", "postgresql://")
    if "sslmode=" not in dsn and "localhost" not in dsn and "127.0.0.1" not in dsn:
        dsn += ("&" if "?" in dsn else "?") + "sslmode=require"

    print("\n" + "=" * 76)
    print("NEON POSTGRESQL PRESENCE & INDEX DIAGNOSTICS")
    print("=" * 76)

    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            # 1. Verify pg_trgm extension and GIN indexes
            cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname = 'pg_trgm';")
            ext = cur.fetchone()
            print(f"pg_trgm extension : {ext if ext else 'MISSING (run backend/sql/neon_search_schema.sql!)'}")

            cur.execute(
                """
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE tablename IN ('narrator_refs', 'narrator_aliases')
                ORDER BY tablename, indexname;
                """
            )
            indexes = cur.fetchall()
            print(f"Search indexes    : {len(indexes)} found")
            for idx in indexes:
                print(f"  - {idx['indexname']}")

            # 2. Check book/volume counts currently stored in narrator_refs
            cur.execute(
                """
                SELECT book_title, volume, COUNT(*) AS cnt
                FROM narrator_refs
                GROUP BY book_title, volume
                ORDER BY book_title, volume;
                """
            )
            stored = cur.fetchall()
            print(f"\nCurrently indexed in `narrator_refs` ({len(stored)} book-volumes):")
            if not stored:
                print("  (EMPTY — 0 rows in narrator_refs!)")
            for row in stored:
                print(f"  - {row['book_title']} | Vol. {row['volume']} -> {row['cnt']} rows")

            # 3. Check exact ref_hash presence for each sampled entry
            print(f"\nPresence check for sampled entries (book={book_title!r}, vol={volume!r}):")
            for idx, entry in enumerate(entries, start=1):
                cur.execute(
                    "SELECT id, book_title, volume, page, entry_no FROM narrator_refs WHERE ref_hash = %s;",
                    (entry.ref_hash,),
                )
                hit = cur.fetchone()
                if hit:
                    print(
                        f"  [{idx}] PRESENT in DB (id={hit['id']}, page={hit['page']}, entry={hit['entry_no']}) "
                        f"hash={entry.ref_hash[:12]}"
                    )
                else:
                    # Also check if same heading_norm exists under a different book_title/hash
                    cur.execute(
                        "SELECT id, book_title, volume FROM narrator_refs WHERE heading_norm = %s LIMIT 1;",
                        (entry.heading_norm,),
                    )
                    alt = cur.fetchone()
                    if alt:
                        print(
                            f"  [{idx}] HASH MISMATCH (heading exists under book={alt['book_title']!r}, "
                            f"vol={alt['volume']!r}, id={alt['id']})"
                        )
                    else:
                        print(f"  [{idx}] NOT IN DB — hash={entry.ref_hash[:12]} heading_norm={entry.heading_norm[:60]!r}")

            # 4. Test sample search query directly against Neon
            if sample_query:
                q_norm = normalize_arabic(sample_query)
                q_like = f"%{q_norm}%"
                cur.execute(
                    """
                    SELECT id, book_title, volume, page, entry_no, heading_display
                    FROM narrator_refs
                    WHERE heading_norm = %s OR heading_norm LIKE %s OR body_norm LIKE %s
                    LIMIT 5;
                    """,
                    (q_norm, q_like, q_like),
                )
                hits = cur.fetchall()
                print(f"\nDirect SQL probe for query={sample_query!r} (normalized={q_norm!r}): {len(hits)} hit(s)")
                for h in hits:
                    print(
                        f"  -> id={h['id']} [{h['book_title']} • Vol.{h['volume']} • p.{h['page']} • #{h['entry_no']}] "
                        f"{h['heading_display'][:80]}"
                    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect EPUB extraction blocks, Arabic normalization, anti-hallucination gate, and Neon DB presence."
    )
    parser.add_argument("--epub", required=True, help="Path to local .epub file")
    parser.add_argument("--book-title", default="", help="Canonical book title (defaults to EPUB title or filename)")
    parser.add_argument("--volume", default="1", help="Volume identifier (default: 1)")
    parser.add_argument("--sample", type=int, default=8, help="Number of extracted blocks to display (default: 8)")
    parser.add_argument("--query", default=None, help="Optional narrator query to test against extracted blocks & DB")
    parser.add_argument("--check-db", action="store_true", help="Connect to DATABASE_URL and verify presence in Neon")
    args = parser.parse_args()

    epub_path = Path(args.epub)
    if not epub_path.exists():
        print(f"ERROR: EPUB file not found: {epub_path}", file=sys.stderr)
        return 1

    epub_bytes = epub_path.read_bytes()
    book_title = args.book_title.strip() or epub_path.stem

    print("=" * 76)
    print(f"EPUB INGESTION DIAGNOSTIC: {epub_path.name} ({len(epub_bytes):,} bytes)")
    print("=" * 76)

    report = EpubService.validate_and_extract_epub(epub_bytes, manual_title=book_title)
    print(f"Validation Status : {report.status}")
    print(f"Detected Title    : {report.metadata.title}")
    print(f"Detected Author   : {report.metadata.creator}")
    print(f"Pages Extracted   : {report.total_pages}")
    print(f"Chapters Detected : {len(report.chapters_detected)}")
    print(f"Arabic Ratio      : {report.overall_arabic_ratio:.1%} ({report.total_arabic_characters:,} Arabic chars)")
    if report.rejection_reasons:
        print(f"Rejection Reasons : {report.rejection_reasons}")
        return 2

    entries, rejected_count = EpubService.extract_narrator_entries(
        report=report,
        book_title=book_title,
        volume=str(args.volume),
    )
    print(f"Narrator Entries  : {len(entries)} passed Anti-Hallucination Gate ({rejected_count} rejected)")

    sample_entries = entries[: max(1, args.sample)]
    print("\n" + "-" * 76)
    print(f"SAMPLE EXTRACTED BLOCKS (showing {len(sample_entries)} of {len(entries)})")
    print("-" * 76)

    page_text_lookup = {p.page_index: p.text_arabic for p in report.pages}
    for idx, entry in enumerate(sample_entries, start=1):
        gate_ok = verify_verbatim_in_source(entry.heading_display, entry.body_display) or any(
            verify_verbatim_in_source(entry.heading_display, txt) for txt in page_text_lookup.values()
        )
        print(f"\n[Block #{idx}] vol={entry.volume} | page={entry.page} | entry_no={entry.entry_no} | hash={entry.ref_hash[:12]}")
        print(f"  Verbatim Gate   : {'PASS' if gate_ok else 'FAIL'}")
        print(f"  heading_display : {entry.heading_display}")
        print(f"  heading_norm    : {entry.heading_norm}")
        print(f"  body_display    : {collapse_whitespace(entry.body_display)[:220]}")
        print(f"  body_norm       : {entry.body_norm[:220]}")

    if args.query:
        q_norm = normalize_arabic(args.query)
        q_tokens = [t for t in q_norm.split() if len(t) >= 2]
        heading_hits = [e for e in entries if q_norm in e.heading_norm or (len(q_tokens) > 1 and all(t in e.heading_norm for t in q_tokens))]
        body_hits = [e for e in entries if q_norm in e.body_norm or (len(q_tokens) > 1 and all(t in e.body_norm for t in q_tokens))]
        print("\n" + "-" * 76)
        print(f"LOCAL EPUB SEARCH SIMULATION FOR: {args.query!r}")
        print(f"  Normalized Query : {q_norm!r}")
        print(f"  Query Tokens     : {q_tokens}")
        print(f"  Heading Matches  : {len(heading_hits)}")
        print(f"  Body Matches     : {len(body_hits)}")
        for hit in heading_hits[:5]:
            print(f"    [HEADING HIT] p.{hit.page} #{hit.entry_no}: {hit.heading_display[:90]}")
        if not heading_hits:
            for hit in body_hits[:5]:
                print(f"    [BODY HIT]    p.{hit.page} #{hit.entry_no}: {hit.heading_display[:90]}")

    if args.check_db:
        db_url = os.getenv("DATABASE_URL", "").strip()
        if not db_url:
            print("\n[DB CHECK SKIPPED] DATABASE_URL environment variable is not set.")
        else:
            _check_database_presence(
                entries=sample_entries,
                book_title=book_title,
                volume=str(args.volume),
                sample_query=args.query,
                database_url=db_url,
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
