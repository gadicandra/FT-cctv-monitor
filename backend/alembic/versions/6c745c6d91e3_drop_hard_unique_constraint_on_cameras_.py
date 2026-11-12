# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""drop hard unique constraint on cameras.name

Revision ID: 6c745c6d91e3
Revises: 6e533059f59e
Create Date: 2026-09-16 10:41:36.309647

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6c745c6d91e3'
down_revision: Union[str, None] = '6e533059f59e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # FR-03: camera names must be unique among non-deleted cameras only --
    # a soft-deleted camera must not permanently block reuse of its name.
    # That check belongs at the application layer (backend/app/api/cameras.py),
    # since a plain unique index has no notion of is_deleted. Enforced here
    # as a non-unique index, kept only for lookup performance.
    op.drop_index(op.f('ix_cameras_name'), table_name='cameras')
    op.create_index(op.f('ix_cameras_name'), 'cameras', ['name'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_cameras_name'), table_name='cameras')
    op.create_index(op.f('ix_cameras_name'), 'cameras', ['name'], unique=True)
