"""004_ocr_and_indexing_metadata

Revision ID: 004_ocr_and_indexing_metadata
Revises: 003_durable_gcs_book_volume_metadata
Create Date: 2026-11-10 06:45:00.000000

Adds genuinely missing OCR and persistent background indexing metadata columns while
preserving all existing database records:
1. 'book_pages':
   - extraction_method ('TEXT_LAYER', 'OCR', 'MIXED_TEXT_AND_OCR', 'MANUAL_REVIEW_REQUIRED')
   - ocr_confidence (0-100 integer confidence score)
   - needs_manual_review (boolean flag for unreadable or low-confidence pages)
2. 'index_jobs':
   - max_retries (maximum automatic retry attempts for background workers)
   - ocr_pages_processed (count of pages extracted via Arabic OCR)
   - pages_needing_manual_review (count of unreadable/low-confidence pages flagged for review)
   - started_at (UTC timestamp when background worker began execution)
   - completed_at (UTC timestamp when background worker finished execution)
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '004_ocr_and_indexing_metadata'
down_revision: Union[str, None] = '003_durable_gcs_book_volume_metadata'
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


def upgrade() -> None:
    # 1. book_pages OCR & manual review columns
    bp_cols = _existing_columns('book_pages')
    bp_idxs = _existing_indexes('book_pages')

    if 'extraction_method' not in bp_cols:
        op.add_column(
            'book_pages',
            sa.Column('extraction_method', sa.String(length=32), nullable=False, server_default='TEXT_LAYER')
        )
    if 'ocr_confidence' not in bp_cols:
        op.add_column(
            'book_pages',
            sa.Column('ocr_confidence', sa.Integer(), nullable=False, server_default='100')
        )
    if 'needs_manual_review' not in bp_cols:
        op.add_column(
            'book_pages',
            sa.Column('needs_manual_review', sa.Boolean(), nullable=False, server_default=sa.text('false'))
        )
    if op.f('ix_book_pages_needs_manual_review') not in bp_idxs:
        op.create_index(
            op.f('ix_book_pages_needs_manual_review'),
            'book_pages',
            ['needs_manual_review'],
            unique=False
        )

    # 2. index_jobs persistent background worker & OCR metrics columns
    ij_cols = _existing_columns('index_jobs')
    if 'max_retries' not in ij_cols:
        op.add_column(
            'index_jobs',
            sa.Column('max_retries', sa.Integer(), nullable=False, server_default='3')
        )
    if 'ocr_pages_processed' not in ij_cols:
        op.add_column(
            'index_jobs',
            sa.Column('ocr_pages_processed', sa.Integer(), nullable=False, server_default='0')
        )
    if 'pages_needing_manual_review' not in ij_cols:
        op.add_column(
            'index_jobs',
            sa.Column('pages_needing_manual_review', sa.Integer(), nullable=False, server_default='0')
        )
    if 'started_at' not in ij_cols:
        op.add_column(
            'index_jobs',
            sa.Column('started_at', sa.DateTime(timezone=True), nullable=True)
        )
    if 'completed_at' not in ij_cols:
        op.add_column(
            'index_jobs',
            sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    bind = op.get_bind()
    ij_cols = _existing_columns('index_jobs')
    bp_cols = _existing_columns('book_pages')
    bp_idxs = _existing_indexes('book_pages')

    if bind.dialect.name == 'sqlite':
        with op.batch_alter_table('index_jobs') as batch_op:
            for col in ('completed_at', 'started_at', 'pages_needing_manual_review', 'ocr_pages_processed', 'max_retries'):
                if col in ij_cols:
                    batch_op.drop_column(col)
        with op.batch_alter_table('book_pages') as batch_op:
            if op.f('ix_book_pages_needs_manual_review') in bp_idxs:
                batch_op.drop_index(op.f('ix_book_pages_needs_manual_review'))
            for col in ('needs_manual_review', 'ocr_confidence', 'extraction_method'):
                if col in bp_cols:
                    batch_op.drop_column(col)
    else:
        for col in ('completed_at', 'started_at', 'pages_needing_manual_review', 'ocr_pages_processed', 'max_retries'):
            if col in ij_cols:
                op.drop_column('index_jobs', col)
        if op.f('ix_book_pages_needs_manual_review') in bp_idxs:
            op.drop_index(op.f('ix_book_pages_needs_manual_review'), table_name='book_pages')
        for col in ('needs_manual_review', 'ocr_confidence', 'extraction_method'):
            if col in bp_cols:
                op.drop_column('book_pages', col)

