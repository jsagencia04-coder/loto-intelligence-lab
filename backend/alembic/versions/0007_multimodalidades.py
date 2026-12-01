"""Multimodalidades: campo extra nos concursos e agenda de sincronização a cada 30 minutos.

Revision ID: 0007
Revises: 0006
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("draws", sa.Column("extra", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("draws", "extra")
