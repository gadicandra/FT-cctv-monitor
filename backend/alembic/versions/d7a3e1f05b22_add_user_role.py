# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""add users.role (developer | viewer)

Existing accounts become developers so nobody loses access on upgrade;
new accounts are viewers unless created with --role developer.

Revision ID: d7a3e1f05b22
Revises: c41a7e2d9b10
Create Date: 2026-12-05 10:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'd7a3e1f05b22'
down_revision: Union[str, None] = 'c41a7e2d9b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('role', sa.String(), nullable=False, server_default='developer'))

def downgrade() -> None:
    with op.batch_alter_table('users') as batch:
        batch.drop_column('role')
