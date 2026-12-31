from collections.abc import Callable

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.integrations.event_message import OutboxMessage
from src.models.processed_event import ProcessedEvent


class EventConsumer:
    """Runs a consumer handler once per event within its database transaction."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        handler: Callable[[OutboxMessage, Session], None]
    ):
        self.session_factory = session_factory
        self.handler = handler

    def consume(self, event: OutboxMessage) -> bool:
        db = self.session_factory()
        try:
            with db.begin():
                db.add(ProcessedEvent(event_id=event.id))
                db.flush()
                self.handler(event, db)
        except IntegrityError:
            db.rollback()
            if db.get(ProcessedEvent, event.id) is not None:
                return False
            raise
        finally:
            db.close()
        return True
