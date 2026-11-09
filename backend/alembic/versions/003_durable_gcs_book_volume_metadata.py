"""003_durable_gcs_book_volume_metadata

Revision ID: 003_durable_gcs_book_volume_metadata
Revises: 002_production_schema_repair
Create Date: 2026-11-09 11:25:00.000000

Adds durable Google Cloud Storage and processing status columns to 'book_volumes'
so uploaded PDF metadata persists across backend restarts and multiple instances:
- gcs_bucket_name
- gcs_object_name
- original_filename
- content_type
- storage_backend
- processing_status
- uploaded_at
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '003_durable_gcs_book_volume_metadata'
down_revision: Union[str, None] = '002_production_schema_repair'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('book_volumes', sa.Column('gcs_bucket_name', sa.String(length=255), nullable=True))
    op.add_column('book_volumes', sa.Column('gcs_object_name', sa.String(length=512), nullable=True))
    op.add_column('book_volumes', sa.Column('original_filename', sa.String(length=255), nullable=True))
    op.add_column('book_volumes', sa.Column('content_type', sa.String(length=128), nullable=True, server_default='application/pdf'))
    op.add_column('book_volumes', sa.Column('storage_backend', sa.String(length=64), nullable=True, server_default='google_cloud_storage'))
    op.add_column('book_volumes', sa.Column('processing_status', sa.String(length=32), nullable=False, server_default='PENDING'))
    op.add_column('book_volumes', sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_book_volumes_processing_status'), 'book_volumes', ['processing_status'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_book_volumes_processing_status'), table_name='book_volumes')
    op.drop_column('book_volumes', 'uploaded_at')
    op.drop_column('book_volumes', 'processing_status')
    op.drop_column('book_volumes', 'storage_backend')
    op.drop_column('book_volumes', 'content_type')
    op.drop_column('book_volumes', 'original_filename')
    op.drop_column('book_volumes', 'gcs_object_name')
    op.drop_column('book_volumes', 'gcs_bucket_name')
