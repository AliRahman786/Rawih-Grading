"""002_production_schema_repair

Revision ID: 002_production_schema_repair
Revises: 001_initial_schema
Create Date: 2026-11-09 10:00:00.000000

Repairs schema drift between SQLAlchemy models and initial migration:
1. Adds missing columns on 'books': editor, publication_year, copyright_info.
2. Creates 'scholars' table for canonical Jarh wa Ta'dil critics.
3. Adds 'scholar_id' foreign key column on 'scholarly_statements'.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '002_production_schema_repair'
down_revision: Union[str, None] = '001_initial_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add missing columns to 'books' table
    op.add_column('books', sa.Column('editor', sa.String(length=255), nullable=True))
    op.add_column('books', sa.Column('publication_year', sa.Integer(), nullable=True))
    op.add_column('books', sa.Column('copyright_info', sa.Text(), nullable=True))

    # 2. Create 'scholars' table
    op.create_table(
        'scholars',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('canonical_name_arabic', sa.String(length=255), nullable=False),
        sa.Column('canonical_name_english', sa.String(length=255), nullable=False),
        sa.Column('kunya_arabic', sa.String(length=128), nullable=True),
        sa.Column('death_year_hijri', sa.Integer(), nullable=True),
        sa.Column('critical_methodology_tier', sa.String(length=64), nullable=True, server_default='moderate'),
        sa.Column('biography_notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_scholars_canonical_name_arabic'), 'scholars', ['canonical_name_arabic'], unique=True)
    op.create_index(op.f('ix_scholars_canonical_name_english'), 'scholars', ['canonical_name_english'], unique=False)
    op.create_index(op.f('ix_scholars_death_year_hijri'), 'scholars', ['death_year_hijri'], unique=False)

    # 3. Add 'scholar_id' foreign key to 'scholarly_statements'
    bind = op.get_bind()
    if bind.dialect.name == 'sqlite':
        with op.batch_alter_table('scholarly_statements') as batch_op:
            batch_op.add_column(sa.Column('scholar_id', sa.String(length=36), nullable=True))
            batch_op.create_index(op.f('ix_scholarly_statements_scholar_id'), ['scholar_id'], unique=False)
            batch_op.create_foreign_key(
                'fk_scholarly_statements_scholar_id',
                'scholars',
                ['scholar_id'],
                ['id'],
                ondelete='SET NULL'
            )
    else:
        op.add_column('scholarly_statements', sa.Column('scholar_id', sa.String(length=36), nullable=True))
        op.create_index(op.f('ix_scholarly_statements_scholar_id'), 'scholarly_statements', ['scholar_id'], unique=False)
        op.create_foreign_key(
            'fk_scholarly_statements_scholar_id',
            'scholarly_statements',
            'scholars',
            ['scholar_id'],
            ['id'],
            ondelete='SET NULL'
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == 'sqlite':
        with op.batch_alter_table('scholarly_statements') as batch_op:
            batch_op.drop_constraint('fk_scholarly_statements_scholar_id', type_='foreignkey')
            batch_op.drop_index(op.f('ix_scholarly_statements_scholar_id'))
            batch_op.drop_column('scholar_id')
    else:
        op.drop_constraint('fk_scholarly_statements_scholar_id', 'scholarly_statements', type_='foreignkey')
        op.drop_index(op.f('ix_scholarly_statements_scholar_id'), table_name='scholarly_statements')
        op.drop_column('scholarly_statements', 'scholar_id')

    op.drop_index(op.f('ix_scholars_death_year_hijri'), table_name='scholars')
    op.drop_index(op.f('ix_scholars_canonical_name_english'), table_name='scholars')
    op.drop_index(op.f('ix_scholars_canonical_name_arabic'), table_name='scholars')
    op.drop_table('scholars')

    op.drop_column('books', 'copyright_info')
    op.drop_column('books', 'publication_year')
    op.drop_column('books', 'editor')

