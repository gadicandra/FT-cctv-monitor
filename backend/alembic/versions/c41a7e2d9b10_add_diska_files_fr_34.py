# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""add diska_files table (FR-34)

Revision ID: c41a7e2d9b10
Revises: b309d8f4e8a7
Create Date: 2026-11-06 09:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c41a7e2d9b10'
down_revision: Union[str, None] = 'b309d8f4e8a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table('diska_files',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('camera_id', sa.Integer(), nullable=False),
    sa.Column('path', sa.String(), nullable=False),
    sa.Column('etag', sa.String(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=True),
    sa.Column('status', sa.String(), nullable=False),
    sa.Column('error_message', sa.String(), nullable=True),
    sa.Column('session_id', sa.Integer(), nullable=True),
    sa.Column('recording_start', sa.DateTime(), nullable=True),
    sa.Column('overspeed_count', sa.Integer(), nullable=True),
    sa.Column('result_dir', sa.String(), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('processed_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['camera_id'], ['cameras.id'], ),
    sa.ForeignKeyConstraint(['session_id'], ['processing_sessions.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_diska_files_id'), 'diska_files', ['id'], unique=False)

def downgrade() -> None:
    op.drop_index(op.f('ix_diska_files_id'), table_name='diska_files')
    op.drop_table('diska_files')
