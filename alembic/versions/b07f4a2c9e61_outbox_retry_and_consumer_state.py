"""add outbox retry, dead-letter, and consumer state

Revision ID: b07f4a2c9e61
Revises: 9a30ce4f6b27
Create Date: 2026-12-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b07f4a2c9e61"
down_revision: Union[str, Sequence[str], None] = "9a30ce4f6b27"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "outbox_events",
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'PENDING'")
        )
    )
    op.add_column(
        "outbox_events",
        sa.Column(
            "attempt_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0")
        )
    )
    op.add_column(
        "outbox_events",
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True)
    )
    op.add_column(
        "outbox_events",
        sa.Column("processing_started_at", sa.DateTime(), nullable=True)
    )
    op.add_column(
        "outbox_events",
        sa.Column("processing_token", sa.String(length=36), nullable=True)
    )
    op.add_column(
        "outbox_events",
        sa.Column("last_error", sa.Text(), nullable=True)
    )
    op.add_column(
        "outbox_events",
        sa.Column("dead_lettered_at", sa.DateTime(), nullable=True)
    )
    op.execute(
        "UPDATE outbox_events SET status = 'PUBLISHED' WHERE published = TRUE"
    )
    op.create_index(
        "ix_outbox_events_status_next_attempt",
        "outbox_events",
        ["status", "next_attempt_at"]
    )
    op.create_table(
        "dead_letter_events",
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column("original_created_at", sa.DateTime(), nullable=False),
        sa.Column("dead_lettered_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["outbox_events.id"]),
        sa.PrimaryKeyConstraint("event_id")
    )
    op.create_table(
        "processed_events",
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("event_id")
    )


def downgrade() -> None:
    op.drop_table("processed_events")
    op.drop_table("dead_letter_events")
    op.drop_index(
        "ix_outbox_events_status_next_attempt",
        table_name="outbox_events"
    )
    op.drop_column("outbox_events", "dead_lettered_at")
    op.drop_column("outbox_events", "last_error")
    op.drop_column("outbox_events", "processing_token")
    op.drop_column("outbox_events", "processing_started_at")
    op.drop_column("outbox_events", "next_attempt_at")
    op.drop_column("outbox_events", "attempt_count")
    op.drop_column("outbox_events", "status")
