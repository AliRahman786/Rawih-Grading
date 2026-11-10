"""001_initial_schema

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-07 10:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '001_initial_schema'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users
    op.create_table(
        'users',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('hashed_password', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=True),
        sa.Column('role', sa.String(length=32), nullable=False, server_default='viewer'),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
    op.create_index(op.f('ix_users_role'), 'users', ['role'], unique=False)

    # 2. books
    op.create_table(
        'books',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('slug', sa.String(length=128), nullable=False),
        sa.Column('title_arabic', sa.String(length=255), nullable=False),
        sa.Column('title_english', sa.String(length=255), nullable=False),
        sa.Column('author_arabic', sa.String(length=255), nullable=False),
        sa.Column('author_english', sa.String(length=255), nullable=False),
        sa.Column('author_death_year_hijri', sa.Integer(), nullable=True),
        sa.Column('edition', sa.String(length=128), nullable=True),
        sa.Column('publisher', sa.String(length=255), nullable=True),
        sa.Column('total_volumes', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_books_slug'), 'books', ['slug'], unique=True)
    op.create_index(op.f('ix_books_title_arabic'), 'books', ['title_arabic'], unique=False)
    op.create_index(op.f('ix_books_title_english'), 'books', ['title_english'], unique=False)
    op.create_index(op.f('ix_books_author_arabic'), 'books', ['author_arabic'], unique=False)
    op.create_index(op.f('ix_books_author_english'), 'books', ['author_english'], unique=False)
    op.create_index(op.f('ix_books_author_death_year_hijri'), 'books', ['author_death_year_hijri'], unique=False)

    # 3. book_volumes
    op.create_table(
        'book_volumes',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('book_id', sa.String(length=36), nullable=False),
        sa.Column('volume_number', sa.Integer(), nullable=False),
        sa.Column('volume_title', sa.String(length=255), nullable=True),
        sa.Column('total_pages', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('pdf_storage_path', sa.String(length=512), nullable=True),
        sa.Column('file_size_bytes', sa.Integer(), nullable=True),
        sa.Column('pdf_sha256', sa.String(length=64), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['book_id'], ['books.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('book_id', 'volume_number', name='uq_book_volume_number')
    )
    op.create_index(op.f('ix_book_volumes_book_id'), 'book_volumes', ['book_id'], unique=False)
    op.create_index(op.f('ix_book_volumes_pdf_sha256'), 'book_volumes', ['pdf_sha256'], unique=False)

    # 4. book_pages
    op.create_table(
        'book_pages',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('book_id', sa.String(length=36), nullable=False),
        sa.Column('volume_id', sa.String(length=36), nullable=False),
        sa.Column('pdf_page_number', sa.Integer(), nullable=False),
        sa.Column('printed_page_number', sa.Integer(), nullable=True),
        sa.Column('page_text_arabic', sa.Text(), nullable=False),
        sa.Column('searchable_text', sa.Text(), nullable=True),
        sa.Column('character_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('quality_score', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('is_text_layer_valid', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['book_id'], ['books.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volume_id'], ['book_volumes.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('volume_id', 'pdf_page_number', name='uq_volume_pdf_page')
    )
    op.create_index(op.f('ix_book_pages_book_id'), 'book_pages', ['book_id'], unique=False)
    op.create_index(op.f('ix_book_pages_volume_id'), 'book_pages', ['volume_id'], unique=False)
    op.create_index(op.f('ix_book_pages_pdf_page_number'), 'book_pages', ['pdf_page_number'], unique=False)
    op.create_index(op.f('ix_book_pages_printed_page_number'), 'book_pages', ['printed_page_number'], unique=False)

    # 5. narrators
    op.create_table(
        'narrators',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('canonical_name_arabic', sa.String(length=255), nullable=False),
        sa.Column('canonical_name_english', sa.String(length=255), nullable=False),
        sa.Column('normalized_search_name', sa.String(length=255), nullable=True),
        sa.Column('normalized_search_translit', sa.String(length=255), nullable=True),
        sa.Column('kunya_arabic', sa.String(length=128), nullable=True),
        sa.Column('kunya_english', sa.String(length=128), nullable=True),
        sa.Column('laqab_arabic', sa.String(length=128), nullable=True),
        sa.Column('nasab_arabic', sa.Text(), nullable=True),
        sa.Column('tabaqah', sa.String(length=128), nullable=False),
        sa.Column('birth_year_hijri', sa.Integer(), nullable=True),
        sa.Column('death_year_hijri', sa.Integer(), nullable=True),
        sa.Column('places_of_stay', sa.String(length=255), nullable=True),
        sa.Column('biography_summary', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_narrators_canonical_name_arabic'), 'narrators', ['canonical_name_arabic'], unique=False)
    op.create_index(op.f('ix_narrators_canonical_name_english'), 'narrators', ['canonical_name_english'], unique=False)
    op.create_index(op.f('ix_narrators_normalized_search_name'), 'narrators', ['normalized_search_name'], unique=False)
    op.create_index(op.f('ix_narrators_normalized_search_translit'), 'narrators', ['normalized_search_translit'], unique=False)
    op.create_index(op.f('ix_narrators_kunya_arabic'), 'narrators', ['kunya_arabic'], unique=False)
    op.create_index(op.f('ix_narrators_kunya_english'), 'narrators', ['kunya_english'], unique=False)
    op.create_index(op.f('ix_narrators_tabaqah'), 'narrators', ['tabaqah'], unique=False)
    op.create_index(op.f('ix_narrators_death_year_hijri'), 'narrators', ['death_year_hijri'], unique=False)

    # 6. narrator_aliases
    op.create_table(
        'narrator_aliases',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('narrator_id', sa.String(length=36), nullable=False),
        sa.Column('alias_arabic', sa.String(length=255), nullable=False),
        sa.Column('alias_english', sa.String(length=255), nullable=True),
        sa.Column('alias_type', sa.String(length=64), nullable=False, server_default='alternative_name'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['narrator_id'], ['narrators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('narrator_id', 'alias_arabic', name='uq_narrator_alias_arabic')
    )
    op.create_index(op.f('ix_narrator_aliases_narrator_id'), 'narrator_aliases', ['narrator_id'], unique=False)
    op.create_index(op.f('ix_narrator_aliases_alias_arabic'), 'narrator_aliases', ['alias_arabic'], unique=False)
    op.create_index(op.f('ix_narrator_aliases_alias_english'), 'narrator_aliases', ['alias_english'], unique=False)

    # 7. narrator_relationships
    op.create_table(
        'narrator_relationships',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('narrator_id', sa.String(length=36), nullable=False),
        sa.Column('related_narrator_id', sa.String(length=36), nullable=False),
        sa.Column('relationship_type', sa.String(length=64), nullable=False),
        sa.Column('transmission_status', sa.String(length=64), nullable=False, server_default='verified_sama'),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['narrator_id'], ['narrators.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['related_narrator_id'], ['narrators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('narrator_id', 'related_narrator_id', 'relationship_type', name='uq_narrator_relationship_pair')
    )
    op.create_index(op.f('ix_narrator_relationships_narrator_id'), 'narrator_relationships', ['narrator_id'], unique=False)
    op.create_index(op.f('ix_narrator_relationships_related_narrator_id'), 'narrator_relationships', ['related_narrator_id'], unique=False)
    op.create_index(op.f('ix_narrator_relationships_relationship_type'), 'narrator_relationships', ['relationship_type'], unique=False)

    # 8. scholarly_statements
    op.create_table(
        'scholarly_statements',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('narrator_id', sa.String(length=36), nullable=False),
        sa.Column('scholar_name_arabic', sa.String(length=255), nullable=False),
        sa.Column('scholar_name_english', sa.String(length=255), nullable=False),
        sa.Column('scholar_death_year_hijri', sa.Integer(), nullable=True),
        sa.Column('verdict_type', sa.String(length=32), nullable=False),
        sa.Column('grade_term_arabic', sa.String(length=128), nullable=False),
        sa.Column('grade_term_english', sa.String(length=128), nullable=False),
        sa.Column('attribution_type', sa.String(length=32), nullable=False, server_default='DIRECT_STATEMENT'),
        sa.Column('extraction_confidence', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('verification_status', sa.String(length=32), nullable=False, server_default='pending_review'),
        sa.Column('statement_arabic', sa.Text(), nullable=False),
        sa.Column('statement_english', sa.Text(), nullable=True),
        sa.Column('statement_roman_urdu', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['narrator_id'], ['narrators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scholarly_statements_narrator_id'), 'scholarly_statements', ['narrator_id'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_scholar_name_arabic'), 'scholarly_statements', ['scholar_name_arabic'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_scholar_name_english'), 'scholarly_statements', ['scholar_name_english'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_scholar_death_year_hijri'), 'scholarly_statements', ['scholar_death_year_hijri'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_verdict_type'), 'scholarly_statements', ['verdict_type'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_attribution_type'), 'scholarly_statements', ['attribution_type'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_verification_status'), 'scholarly_statements', ['verification_status'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_grade_term_arabic'), 'scholarly_statements', ['grade_term_arabic'], unique=False)
    op.create_index(op.f('ix_scholarly_statements_grade_term_english'), 'scholarly_statements', ['grade_term_english'], unique=False)

    # 9. citations
    op.create_table(
        'citations',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('statement_id', sa.String(length=36), nullable=False),
        sa.Column('book_id', sa.String(length=36), nullable=False),
        sa.Column('volume_id', sa.String(length=36), nullable=False),
        sa.Column('page_id', sa.String(length=36), nullable=False),
        sa.Column('volume_number', sa.Integer(), nullable=False),
        sa.Column('printed_page_number', sa.Integer(), nullable=True),
        sa.Column('pdf_page_number', sa.Integer(), nullable=False),
        sa.Column('arabic_passage', sa.Text(), nullable=False),
        sa.Column('start_char_offset', sa.Integer(), nullable=True),
        sa.Column('end_char_offset', sa.Integer(), nullable=True),
        sa.Column('verification_status', sa.String(length=32), nullable=False, server_default='UNVERIFIED'),
        sa.Column('verification_failure_reasons', sa.Text(), nullable=True),
        sa.Column('pdf_page_url', sa.String(length=512), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['statement_id'], ['scholarly_statements.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['book_id'], ['books.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volume_id'], ['book_volumes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['page_id'], ['book_pages.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_citations_statement_id'), 'citations', ['statement_id'], unique=False)
    op.create_index(op.f('ix_citations_book_id'), 'citations', ['book_id'], unique=False)
    op.create_index(op.f('ix_citations_volume_id'), 'citations', ['volume_id'], unique=False)
    op.create_index(op.f('ix_citations_page_id'), 'citations', ['page_id'], unique=False)
    op.create_index(op.f('ix_citations_pdf_page_number'), 'citations', ['pdf_page_number'], unique=False)
    op.create_index(op.f('ix_citations_verification_status'), 'citations', ['verification_status'], unique=False)

    # 10. index_jobs
    op.create_table(
        'index_jobs',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('book_id', sa.String(length=36), nullable=False),
        sa.Column('volume_id', sa.String(length=36), nullable=True),
        sa.Column('initiated_by_user_id', sa.String(length=36), nullable=True),
        sa.Column('status', sa.String(length=32), nullable=False, server_default='pending'),
        sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('total_pages_detected', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('pages_processed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('statements_extracted', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('overall_quality_score', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error_log', sa.Text(), nullable=True),
        sa.Column('processing_log', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['book_id'], ['books.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['volume_id'], ['book_volumes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['initiated_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_index_jobs_book_id'), 'index_jobs', ['book_id'], unique=False)
    op.create_index(op.f('ix_index_jobs_volume_id'), 'index_jobs', ['volume_id'], unique=False)
    op.create_index(op.f('ix_index_jobs_initiated_by_user_id'), 'index_jobs', ['initiated_by_user_id'], unique=False)
    op.create_index(op.f('ix_index_jobs_status'), 'index_jobs', ['status'], unique=False)

    # 11. bookmarks
    op.create_table(
        'bookmarks',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('narrator_id', sa.String(length=36), nullable=False),
        sa.Column('custom_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['narrator_id'], ['narrators.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'narrator_id', name='uq_user_narrator_bookmark')
    )
    op.create_index(op.f('ix_bookmarks_user_id'), 'bookmarks', ['user_id'], unique=False)
    op.create_index(op.f('ix_bookmarks_narrator_id'), 'bookmarks', ['narrator_id'], unique=False)

    # 12. search_history
    op.create_table(
        'search_history',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=False),
        sa.Column('query_text', sa.String(length=255), nullable=False),
        sa.Column('query_language', sa.String(length=16), nullable=False, server_default='ar'),
        sa.Column('results_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_search_history_user_id'), 'search_history', ['user_id'], unique=False)
    op.create_index(op.f('ix_search_history_query_text'), 'search_history', ['query_text'], unique=False)

    # 13. api_usage
    op.create_table(
        'api_usage',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('user_id', sa.String(length=36), nullable=True),
        sa.Column('endpoint', sa.String(length=128), nullable=False),
        sa.Column('method', sa.String(length=8), nullable=False),
        sa.Column('status_code', sa.Integer(), nullable=False),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('gemini_used', sa.String(length=16), nullable=True),
        sa.Column('tokens_consumed', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('response_time_ms', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_api_usage_user_id'), 'api_usage', ['user_id'], unique=False)
    op.create_index(op.f('ix_api_usage_endpoint'), 'api_usage', ['endpoint'], unique=False)


def downgrade() -> None:
    op.drop_table('api_usage')
    op.drop_table('search_history')
    op.drop_table('bookmarks')
    op.drop_table('index_jobs')
    op.drop_table('citations')
    op.drop_table('scholarly_statements')
    op.drop_table('narrator_relationships')
    op.drop_table('narrator_aliases')
    op.drop_table('narrators')
    op.drop_table('book_pages')
    op.drop_table('book_volumes')
    op.drop_table('books')
    op.drop_table('users')
