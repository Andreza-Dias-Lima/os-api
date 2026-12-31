from src.database.session import SessionLocal
from src.integrations.event_publisher import (
    ConsoleEventPublisher,
    EventPublisher
)
from src.repositories.outbox_repository import OutboxRepository
from src.workers.contracts import OutboxProcessingRepository


def get_outbox_repository() -> OutboxProcessingRepository:
    return OutboxRepository(SessionLocal())


def get_event_publisher() -> EventPublisher:
    return ConsoleEventPublisher()
