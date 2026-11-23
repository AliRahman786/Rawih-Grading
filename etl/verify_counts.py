#!/usr/bin/env python3
"""
Neon PostgreSQL Row Count & Integrity Verification Script for RawihGrading.

Queries `narrator_refs` in Neon and prints:
1. Exact row counts grouped by `(book_title, volume)`.
2. Flags any rows with missing, blank, or non-numeric page numbers.
3. Verifies `pg_trgm` extension and GIN trigram indexes (`idx_alias_trgm`, `idx_heading_trgm`, `idx_body_trgm`).

Usage:
    export DATABASE_URL="postgresql://user:pass@ep-xxxx.neon.tech/neondb?sslmode=require"
    python etl/verify_counts.py
"""
import argparse
import os
import sys
import psycopg


def _normalize_psycopg_url(raw_url: str) -> str:
    url = (raw_url or "").strip()
    if url.startswith("postgresql+psycopg2://"):
        url = "postgresql://" + url[len("postgresql+psycopg2://"):]
    elif url.startswith("postgresql+psycopg://"):
        url = "postgresql://" + url[len("postgresql+psycopg://"):]
    elif url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


def verify_neon_counts(database_url: str) -> int:
    """
    Connects to Neon PostgreSQL, prints counts per book/volume, checks missing page numbers
    and GIN indexes. Returns 0 if healthy, 1 if anomalies are flagged.
    """
    anomalies = 0
    with psycopg.connect(_normalize_psycopg_url(database_url)) as conn:
        with conn.cursor() as cur:
            # 1. Verify pg_trgm extension
            cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname = 'pg_trgm';")
            ext = cur.fetchone()
            print(f"pg_trgm extension: {'INSTALLED v' + ext[1] if ext else 'MISSING!'}")
            if not ext:
                anomalies += 1

            # 2. Verify GIN indexes
            cur.execute(
                """
                SELECT indexname, tablename
                FROM pg_indexes
                WHERE indexname IN ('idx_alias_trgm', 'idx_heading_trgm', 'idx_body_trgm')
                ORDER BY indexname;
                """
            )
            found_indexes = {row[0]: row[1] for row in cur.fetchall()}
            for required_idx in ("idx_alias_trgm", "idx_heading_trgm", "idx_body_trgm"):
                status = f"OK ({found_indexes[required_idx]})" if required_idx in found_indexes else "MISSING!"
                print(f"Index {required_idx}: {status}")
                if required_idx not in found_indexes:
                    anomalies += 1

            # 3. Exact row counts per book/volume
            print("\n--- Indexed Row Counts by Book & Volume ---")
            cur.execute(
                """
                SELECT
                    book_title,
                    volume,
                    COUNT(*) AS entry_count,
                    COUNT(*) FILTER (WHERE page IS NULL OR BTRIM(page) = '' OR page !~ '^[0-9]+$') AS missing_or_bad_pages
                FROM narrator_refs
                GROUP BY book_title, volume
                ORDER BY book_title, volume;
                """
            )
            rows = cur.fetchall()
            if not rows:
                print("(0 rows in narrator_refs)")
            else:
                total_entries = 0
                total_bad_pages = 0
                for book_title, volume, entry_count, bad_pages in rows:
                    total_entries += entry_count
                    total_bad_pages += bad_pages
                    flag = f"  [WARNING: {bad_pages} missing/non-numeric page(s)]" if bad_pages > 0 else "  [OK]"
                    print(f"  • {book_title} | Vol. {volume} | {entry_count:,} entries{flag}")
                print(f"\nTOTAL narrator_refs: {total_entries:,}")
                if total_bad_pages > 0:
                    anomalies += 1
                    print(f"FLAGGED: {total_bad_pages} row(s) have missing or non-numeric page numbers:")
                    cur.execute(
                        """
                        SELECT id, book_title, volume, page, LEFT(heading_display, 60)
                        FROM narrator_refs
                        WHERE page IS NULL OR BTRIM(page) = '' OR page !~ '^[0-9]+$'
                        LIMIT 25;
                        """
                    )
                    for rid, btitle, vol, pg, heading in cur.fetchall():
                        print(f"    id={rid} | {btitle} Vol.{vol} | page={pg!r} | {heading}")

    return 0 if anomalies == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Neon PostgreSQL narrator_refs counts and page numbers.")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""), help="Neon PostgreSQL DATABASE_URL")
    args = parser.parse_args()

    if not args.database_url:
        print("ERROR: DATABASE_URL is required.", file=sys.stderr)
        sys.exit(1)

    sys.exit(verify_neon_counts(args.database_url))


if __name__ == "__main__":
    main()
