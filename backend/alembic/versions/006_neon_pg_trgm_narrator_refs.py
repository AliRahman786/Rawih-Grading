"""006_neon_pg_trgm_narrator_refs

Revision ID: 006_neon_pg_trgm_narrator_refs
Revises: 005_separate_epub_pdf_storage_metadata
Create Date: 2026-11-22 01:30:00.000000

Adds the Neon PostgreSQL pg_trgm deterministic Rijal search schema:
- Enables CREATE EXTENSION IF NOT EXISTS pg_trgm (on PostgreSQL)
- Creates/upgrades narrators, narrator_aliases, and narrator_refs tables
- Adds GIN trigram indexes:
  - idx_alias_trgm ON narrator_aliases USING GIN (alias_norm gin_trgm_ops)
  - idx_heading_trgm ON narrator_refs USING GIN (heading_norm gin_trgm_ops)
  - idx_body_trgm ON narrator_refs USING GIN (body_norm gin_trgm_ops)
Non-destructive on existing databases with prior migrations 001-005.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "006_neon_pg_trgm_narrator_refs"
down_revision: Union[str, None] = "005_separate_epub_pdf_storage_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_tables() -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return set(inspector.get_table_names())


def _existing_columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    tables = _existing_tables()

    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    # 1. narrators table: create if fresh DB, or add deterministic search columns non-destructively
    if "narrators" not in tables:
        op.create_table(
            "narrators",
            sa.Column("narrator_id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("canonical_name", sa.Text(), nullable=False),
            sa.Column("canonical_norm", sa.Text(), nullable=False),
            sa.Column("tabaqah", sa.Text(), nullable=True),
            sa.Column("death_year", sa.Integer(), nullable=True),
        )
    else:
        n_cols = _existing_columns("narrators")
        if "narrator_id" not in n_cols:
            op.add_column("narrators", sa.Column("narrator_id", sa.BigInteger(), nullable=True))
        if "canonical_name" not in n_cols:
            op.add_column("narrators", sa.Column("canonical_name", sa.Text(), nullable=True))
        if "canonical_norm" not in n_cols:
            op.add_column("narrators", sa.Column("canonical_norm", sa.Text(), nullable=True))
        if "death_year" not in n_cols:
            op.add_column("narrators", sa.Column("death_year", sa.Integer(), nullable=True))
        if is_pg:
            op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_narrators_narrator_id ON narrators (narrator_id) WHERE narrator_id IS NOT NULL;")

    # 2. narrator_aliases table: create if fresh DB, or add alias_display & alias_norm columns
    if "narrator_aliases" not in tables:
        op.create_table(
            "narrator_aliases",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True),
            sa.Column("narrator_id", sa.BigInteger(), sa.ForeignKey("narrators.narrator_id", ondelete="CASCADE"), nullable=True),
            sa.Column("alias_display", sa.Text(), nullable=False),
            sa.Column("alias_norm", sa.Text(), nullable=False),
        )
    else:
        na_cols = _existing_columns("narrator_aliases")
        if "alias_display" not in na_cols:
            op.add_column("narrator_aliases", sa.Column("alias_display", sa.Text(), nullable=True))
        if "alias_norm" not in na_cols:
            op.add_column("narrator_aliases", sa.Column("alias_norm", sa.Text(), nullable=True))

    # 3. narrator_refs table: verbatim classical EPUB biography passages
    if "narrator_refs" not in tables:
        narrator_id_col = (
            sa.Column("narrator_id", sa.BigInteger(), nullable=True)
        )
        op.create_table(
            "narrator_refs",
            sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), primary_key=True, autoincrement=True),
            narrator_id_col,
            sa.Column("book_title", sa.Text(), nullable=False),
            sa.Column("edition", sa.Text(), nullable=True),
            sa.Column("volume", sa.Text(), nullable=False),
            sa.Column("page", sa.Text(), nullable=False),
            sa.Column("entry_no", sa.Text(), nullable=True),
            sa.Column("drive_url", sa.Text(), nullable=True),
            sa.Column("heading_display", sa.Text(), nullable=False),
            sa.Column("heading_norm", sa.Text(), nullable=False),
            sa.Column("body_display", sa.Text(), nullable=False),
            sa.Column("body_norm", sa.Text(), nullable=False),
            sa.Column("ref_hash", sa.Text(), nullable=True, unique=True),
        )
        op.create_index("idx_narrator_refs_book_vol", "narrator_refs", ["book_title", "volume"], unique=False)
        op.create_index("idx_narrator_refs_narrator_id", "narrator_refs", ["narrator_id"], unique=False)

    # 4. PostgreSQL pg_trgm GIN indexes
    if is_pg:
        op.execute("CREATE INDEX IF NOT EXISTS idx_alias_trgm ON narrator_aliases USING GIN (alias_norm gin_trgm_ops);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_heading_trgm ON narrator_refs USING GIN (heading_norm gin_trgm_ops);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_body_trgm ON narrator_refs USING GIN (body_norm gin_trgm_ops);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_narrator_refs_heading_norm_eq ON narrator_refs (heading_norm);")
        op.execute("CREATE INDEX IF NOT EXISTS idx_narrator_aliases_norm_eq ON narrator_aliases (alias_norm);")


def downgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    tables = _existing_tables()

    if is_pg:
        op.execute("DROP INDEX IF EXISTS idx_body_trgm;")
        op.execute("DROP INDEX IF EXISTS idx_heading_trgm;")
        op.execute("DROP INDEX IF EXISTS idx_alias_trgm;")
        op.execute("DROP INDEX IF EXISTS idx_narrator_refs_heading_norm_eq;")
        op.execute("DROP INDEX IF EXISTS idx_narrator_aliases_norm_eq;")

    if "narrator_refs" in tables:
        op.drop_table("narrator_refs")
