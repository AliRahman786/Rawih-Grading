"""005_separate_epub_pdf_storage_metadata

Revision ID: 005_separate_epub_pdf_storage_metadata
Revises: 004_ocr_and_indexing_metadata
Create Date: 2026-11-14 07:05:00.000000

Separates EPUB search engine storage metadata from Customer Library PDF storage metadata
on the canonical 'book_volumes' record and adds 'chapter_title' to 'book_pages':
1. 'book_volumes':
   - pdf_total_pages (independent PDF page count)
   - pdf_processing_status (independent PDF storage/processing status)
   - epub_gcs_bucket_name (GCS bucket for EPUB under search-data/)
   - epub_gcs_object_name (GCS object path under search-data/)
   - epub_storage_path (full storage URI for EPUB)
   - epub_original_filename (uploaded EPUB filename)
   - epub_content_type (application/epub+zip)
   - epub_storage_backend (google_cloud_storage or local_development_filesystem)
   - epub_file_size_bytes (EPUB byte size)
   - epub_sha256 (EPUB SHA-256 digest)
   - epub_total_pages (indexed EPUB page/segment count)
   - epub_chapters_count (detected EPUB chapter count)
   - epub_processing_status (INDEXED / FAILED / PENDING)
   - epub_uploaded_at (UTC timestamp of EPUB upload)
2. 'book_pages':
   - chapter_title (extracted EPUB chapter heading)
Preserves 100% of existing books, volumes, pages, narrators, scholarly statements, and citations.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "005_separate_epub_pdf_storage_metadata"
down_revision: Union[str, None] = "004_ocr_and_indexing_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def _existing_indexes(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if table_name not in inspector.get_table_names():
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table_name)}


_NEW_VOLUME_COLUMNS = (
    ("pdf_total_pages", sa.Column("pdf_total_pages", sa.Integer(), nullable=False, server_default="0")),
    ("pdf_processing_status", sa.Column("pdf_processing_status", sa.String(length=32), nullable=True)),
    ("epub_gcs_bucket_name", sa.Column("epub_gcs_bucket_name", sa.String(length=255), nullable=True)),
    ("epub_gcs_object_name", sa.Column("epub_gcs_object_name", sa.String(length=512), nullable=True)),
    ("epub_storage_path", sa.Column("epub_storage_path", sa.String(length=512), nullable=True)),
    ("epub_original_filename", sa.Column("epub_original_filename", sa.String(length=255), nullable=True)),
    ("epub_content_type", sa.Column("epub_content_type", sa.String(length=128), nullable=True)),
    ("epub_storage_backend", sa.Column("epub_storage_backend", sa.String(length=64), nullable=True)),
    ("epub_file_size_bytes", sa.Column("epub_file_size_bytes", sa.Integer(), nullable=True)),
    ("epub_sha256", sa.Column("epub_sha256", sa.String(length=64), nullable=True)),
    ("epub_total_pages", sa.Column("epub_total_pages", sa.Integer(), nullable=False, server_default="0")),
    ("epub_chapters_count", sa.Column("epub_chapters_count", sa.Integer(), nullable=False, server_default="0")),
    ("epub_processing_status", sa.Column("epub_processing_status", sa.String(length=32), nullable=True)),
    ("epub_uploaded_at", sa.Column("epub_uploaded_at", sa.DateTime(timezone=True), nullable=True)),
)


def upgrade() -> None:
    bv_cols = _existing_columns("book_volumes")
    bv_idxs = _existing_indexes("book_volumes")

    for col_name, col_def in _NEW_VOLUME_COLUMNS:
        if col_name not in bv_cols:
            op.add_column("book_volumes", col_def)

    for idx_col in ("pdf_processing_status", "epub_sha256", "epub_processing_status"):
        idx_name = op.f(f"ix_book_volumes_{idx_col}")
        if idx_name not in bv_idxs:
            op.create_index(idx_name, "book_volumes", [idx_col], unique=False)

    # Backfill existing volume records non-destructively
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE book_volumes "
            "SET pdf_total_pages = total_pages, "
            "    pdf_processing_status = processing_status "
            "WHERE pdf_storage_path IS NOT NULL AND pdf_total_pages = 0"
        )
    )
    bind.execute(
        sa.text(
            "UPDATE book_volumes "
            "SET epub_total_pages = total_pages, "
            "    epub_processing_status = processing_status, "
            "    epub_content_type = content_type "
            "WHERE (content_type = 'application/epub+zip' OR storage_backend = 'epub_search_index') "
            "  AND epub_total_pages = 0"
        )
    )

    bp_cols = _existing_columns("book_pages")
    if "chapter_title" not in bp_cols:
        op.add_column(
            "book_pages",
            sa.Column("chapter_title", sa.String(length=255), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    bv_cols = _existing_columns("book_volumes")
    bv_idxs = _existing_indexes("book_volumes")
    bp_cols = _existing_columns("book_pages")

    if bind.dialect.name == "sqlite":
        if "chapter_title" in bp_cols:
            with op.batch_alter_table("book_pages") as batch_op:
                batch_op.drop_column("chapter_title")

        with op.batch_alter_table("book_volumes") as batch_op:
            for idx_col in ("epub_processing_status", "epub_sha256", "pdf_processing_status"):
                idx_name = op.f(f"ix_book_volumes_{idx_col}")
                if idx_name in bv_idxs:
                    batch_op.drop_index(idx_name)
            for col_name, _ in reversed(_NEW_VOLUME_COLUMNS):
                if col_name in bv_cols:
                    batch_op.drop_column(col_name)
    else:
        if "chapter_title" in bp_cols:
            op.drop_column("book_pages", "chapter_title")

        for idx_col in ("epub_processing_status", "epub_sha256", "pdf_processing_status"):
            idx_name = op.f(f"ix_book_volumes_{idx_col}")
            if idx_name in bv_idxs:
                op.drop_index(idx_name, table_name="book_volumes")
        for col_name, _ in reversed(_NEW_VOLUME_COLUMNS):
            if col_name in bv_cols:
                op.drop_column("book_volumes", col_name)
