"""add optimistic-lock version to ordens_servico

Revision ID: 9a30ce4f6b27
Revises: d3a6c7e4f911
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9a30ce4f6b27"
down_revision: Union[str, Sequence[str], None] = "d3a6c7e4f911"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ordens_servico",
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False
        )
    )


def downgrade() -> None:
    op.drop_column("ordens_servico", "version")
