from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class DeadLetterEvent(Base):

    __tablename__ = "dead_letter_events"

    event_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("outbox_events.id"),
        primary_key=True
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    payload: Mapped[dict] = mapped_column(
        JSON,
        nullable=False
    )

    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    last_error: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    original_created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False
    )

    dead_lettered_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False
    )
