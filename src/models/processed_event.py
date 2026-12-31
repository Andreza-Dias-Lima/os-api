from datetime import datetime, UTC

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class ProcessedEvent(Base):

    __tablename__ = "processed_events"

    event_id: Mapped[str] = mapped_column(
        String,
        primary_key=True
    )

    processed_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
