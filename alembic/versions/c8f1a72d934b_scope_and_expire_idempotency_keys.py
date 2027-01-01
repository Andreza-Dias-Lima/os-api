"""scope and expire idempotency keys

Revision ID: c8f1a72d934b
Revises: b07f4a2c9e61
Create Date: 2027-01-01

"""
from datetime import timedelta
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8f1a72d934b"
down_revision: Union[str, Sequence[str], None] = "b07f4a2c9e61"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_OPERATION = "POST:/ordens-servico"
_RETENTION = timedelta(hours=24)


def upgrade() -> None:
    bind = op.get_bind()
    old_table = sa.Table(
        "idempotency_keys",
        sa.MetaData(),
        autoload_with=bind
    )
    new_table = op.create_table(
        "idempotency_keys_scoped",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("chave", sa.String(length=255), nullable=False),
        sa.Column("solicitante_id", sa.String(length=255), nullable=False),
        sa.Column("operacao", sa.String(length=100), nullable=False),
        sa.Column("ordem_servico_id", sa.String(), nullable=False),
        sa.Column("resposta", sa.JSON(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column("expira_em", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "solicitante_id",
            "operacao",
            "chave",
            name="uq_idempotency_scope_key"
        )
    )

    for row in bind.execute(sa.select(old_table)).mappings():
        response = row["resposta"]
        requester_id = (
            response.get("solicitante_id")
            if isinstance(response, dict)
            else None
        )
        if not isinstance(requester_id, str) or not requester_id:
            requester_id = f"legacy:{row['ordem_servico_id']}"

        bind.execute(
            new_table.insert().values(
                id=row["id"],
                chave=row["chave"],
                solicitante_id=requester_id,
                operacao=_OPERATION,
                ordem_servico_id=row["ordem_servico_id"],
                resposta=response,
                criado_em=row["criado_em"],
                expira_em=row["criado_em"] + _RETENTION
            )
        )

    op.drop_table("idempotency_keys")
    op.rename_table("idempotency_keys_scoped", "idempotency_keys")
    op.create_index(
        "ix_idempotency_keys_expira_em",
        "idempotency_keys",
        ["expira_em"]
    )


def downgrade() -> None:
    bind = op.get_bind()
    old_table = sa.Table(
        "idempotency_keys",
        sa.MetaData(),
        autoload_with=bind
    )
    rows = bind.execute(
        sa.select(old_table.c.id, old_table.c.chave)
    ).mappings().all()
    keys = [row["chave"] for row in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError(
            "Cannot downgrade: idempotency keys may repeat across scopes."
        )

    new_table = op.create_table(
        "idempotency_keys_legacy",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("chave", sa.String(length=255), nullable=False),
        sa.Column("ordem_servico_id", sa.String(), nullable=False),
        sa.Column("resposta", sa.JSON(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chave")
    )
    for row in bind.execute(sa.select(old_table)).mappings():
        new_table_row = {
            name: row[name]
            for name in (
                "id",
                "chave",
                "ordem_servico_id",
                "resposta",
                "criado_em"
            )
        }
        bind.execute(new_table.insert().values(**new_table_row))

    op.drop_index(
        "ix_idempotency_keys_expira_em",
        table_name="idempotency_keys"
    )
    op.drop_table("idempotency_keys")
    op.rename_table("idempotency_keys_legacy", "idempotency_keys")
