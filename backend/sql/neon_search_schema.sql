-- =============================================================================
-- RawihGrading Production Neon PostgreSQL Search Schema
-- Deterministic, Zero-Hallucination Hadith Narrator (Rijal) Search Engine
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- 1. Canonical narrators registry
CREATE TABLE IF NOT EXISTS narrators (
    narrator_id BIGSERIAL PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    canonical_norm TEXT NOT NULL,
    tabaqah TEXT,
    death_year INT
);

-- 2. Narrator aliases (kunyah, laqab, alternate spellings)
CREATE TABLE IF NOT EXISTS narrator_aliases (
    id BIGSERIAL PRIMARY KEY,
    narrator_id BIGINT REFERENCES narrators(narrator_id) ON DELETE CASCADE,
    alias_display TEXT NOT NULL,
    alias_norm TEXT NOT NULL
);

-- 3. Verbatim narrator biography references extracted from classical EPUB sources
CREATE TABLE IF NOT EXISTS narrator_refs (
    id BIGSERIAL PRIMARY KEY,
    narrator_id BIGINT REFERENCES narrators(narrator_id) ON DELETE SET NULL,
    book_title TEXT NOT NULL,
    edition TEXT,
    volume TEXT NOT NULL,
    page TEXT NOT NULL,
    entry_no TEXT,
    drive_url TEXT,
    heading_display TEXT NOT NULL,
    heading_norm TEXT NOT NULL,
    body_display TEXT NOT NULL,
    body_norm TEXT NOT NULL,
    ref_hash TEXT UNIQUE
);

-- Trigram GIN indexes for sub-50ms fuzzy & exact Arabic search
CREATE INDEX IF NOT EXISTS idx_alias_trgm
    ON narrator_aliases USING GIN (alias_norm gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_heading_trgm
    ON narrator_refs USING GIN (heading_norm gin_trgm_ops);

CREATE INDEX IF NOT EXISTS idx_body_trgm
    ON narrator_refs USING GIN (body_norm gin_trgm_ops);

-- Supporting B-tree indexes for exact match boost and dynamic book/volume filtering
CREATE INDEX IF NOT EXISTS idx_narrator_refs_book_vol
    ON narrator_refs (book_title, volume);

CREATE INDEX IF NOT EXISTS idx_narrator_refs_heading_norm_eq
    ON narrator_refs (heading_norm);

CREATE INDEX IF NOT EXISTS idx_narrator_aliases_norm_eq
    ON narrator_aliases (alias_norm);
