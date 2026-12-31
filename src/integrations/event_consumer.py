from collections.abc import Callable

from opentelemetry import trace
from opentelemetry.trace import SpanKind
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.integrations.event_message import OutboxMessage
from src.models.processed_event import ProcessedEvent
from src.observability.metrics import record_duplicate_event
from src.observability.tracing import extract_trace_context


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
            with trace.get_tracer(__name__).start_as_current_span(
                "event.consume",
                context=extract_trace_context(event.payload),
                kind=SpanKind.CONSUMER,
                attributes={
                    "messaging.message.id": event.id,
                    "messaging.destination.name": event.event_type
                }
            ) as span:
                try:
                    with db.begin():
                        db.add(ProcessedEvent(event_id=event.id))
                        db.flush()
                        self.handler(event, db)
                except IntegrityError:
                    db.rollback()
                    if db.get(ProcessedEvent, event.id) is not None:
                        span.set_attribute(
                            "messaging.message.duplicate",
                            True
                        )
                        record_duplicate_event()
                        return False
                    raise
        finally:
            db.close()
        return True
