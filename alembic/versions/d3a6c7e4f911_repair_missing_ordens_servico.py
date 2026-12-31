"""repair missing ordens_servico table

Revision ID: d3a6c7e4f911
Revises: bf7e62150b16
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d3a6c7e4f911"
down_revision: Union[str, Sequence[str], None] = "bf7e62150b16"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ordens_servico",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("solicitante_id", sa.String(length=36), nullable=False),
        sa.Column("descricao", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        if_not_exists=True
    )


def downgrade() -> None:
    """Keep the repaired table to avoid dropping existing OS data."""
