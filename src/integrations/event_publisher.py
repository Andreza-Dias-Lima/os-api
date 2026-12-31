from typing import Protocol

from src.integrations.event_message import OutboxMessage


class EventPublishError(Exception):
    """Raised when an event could not be accepted by the external transport."""


class EventPublisher(Protocol):
    def publish(self, evento: OutboxMessage) -> None:
        ...


class ConsoleEventPublisher:
    def publish(self, evento: OutboxMessage) -> None:
        print(f"Publicando evento: {evento.event_type}")