from typing import Protocol

from src.integrations.event_message import OutboxMessage


class EventPublishError(Exception):
    """A transient publishing failure that should be retried."""


class PermanentEventPublishError(EventPublishError):
    """A permanently invalid event that should be sent directly to the DLQ."""


class EventPublisher(Protocol):
    def publish(self, evento: OutboxMessage) -> None:
        ...


class ConsoleEventPublisher:
    def publish(self, evento: OutboxMessage) -> None:
        print(f"Publicando evento: {evento.event_type}")