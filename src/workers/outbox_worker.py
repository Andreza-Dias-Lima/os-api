from collections.abc import Callable
from datetime import UTC, datetime
from time import sleep

from sqlalchemy.orm import Session

from src.database.session import SessionLocal
from src.integrations.event_message import OutboxMessage
from src.integrations.event_publisher import (
    ConsoleEventPublisher,
    EventPublishError,
    EventPublisher
)
from src.models.outbox_event import OutboxStatus
from src.observability.correlation import correlation_id, trace_id
from src.observability.logger import logger
from src.repositories.outbox_repository import OutboxRepository


MAX_ATTEMPTS = 5
BASE_RETRY_SECONDS = 1
MAX_RETRY_SECONDS = 60
PROCESSING_LEASE_SECONDS = 300
BATCH_SIZE = 100


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def processar_outbox(
    publisher: EventPublisher | None = None,
    session_factory: Callable[[], Session] = SessionLocal,
    clock: Callable[[], datetime] = _utc_now
) -> dict[str, int]:
    db = session_factory()
    stats = {
        "published": 0,
        "retry_wait": 0,
        "dead_lettered": 0,
        "lease_lost": 0
    }

    try:
        repository = OutboxRepository(db)
        if publisher is None:
            publisher = ConsoleEventPublisher()
        messages, recovered_to_dlq = repository.reivindicar_disponiveis(
            now=clock(),
            limit=BATCH_SIZE,
            lease_seconds=PROCESSING_LEASE_SECONDS,
            max_attempts=MAX_ATTEMPTS
        )
        stats["dead_lettered"] = recovered_to_dlq

        for message in messages:
            correlation_token = correlation_id.set(
                _event_context(message, "correlation_id")
            )
            trace_token = trace_id.set(_event_context(message, "trace_id"))
            try:
                try:
                    publisher.publish(message)
                except EventPublishError as error:
                    status = repository.registrar_falha(
                        message=message,
                        error=str(error),
                        failed_at=clock(),
                        max_attempts=MAX_ATTEMPTS,
                        base_delay_seconds=BASE_RETRY_SECONDS,
                        max_delay_seconds=MAX_RETRY_SECONDS
                    )
                    if status == OutboxStatus.RETRY_WAIT:
                        stats["retry_wait"] += 1
                        logger.warning(
                            "outbox_publish_failed",
                            extra={
                                "event_id": message.id,
                                "attempt_count": message.attempt_count,
                                "outbox_status": status,
                                "error_type": type(error).__name__
                            }
                        )
                    elif status == OutboxStatus.DEAD_LETTER:
                        stats["dead_lettered"] += 1
                        logger.error(
                            "outbox_event_dead_lettered",
                            extra={
                                "event_id": message.id,
                                "attempt_count": message.attempt_count,
                                "outbox_status": status,
                                "error_type": type(error).__name__
                            }
                        )
                    else:
                        stats["lease_lost"] += 1
                        logger.warning(
                            "outbox_lease_lost",
                            extra={
                                "event_id": message.id,
                                "operation": "record_failure"
                            }
                        )
                    continue
                except Exception as error:
                    logger.exception(
                        "outbox_publish_unexpected_failure",
                        extra={
                            "event_id": message.id,
                            "attempt_count": message.attempt_count,
                            "error_type": type(error).__name__
                        }
                    )
                    raise

                if repository.marcar_como_publicado(message, clock()):
                    stats["published"] += 1
                    logger.info(
                        "outbox_event_published",
                        extra={"event_id": message.id}
                    )
                else:
                    stats["lease_lost"] += 1
                    logger.warning(
                        "outbox_lease_lost",
                        extra={
                            "event_id": message.id,
                            "operation": "confirm_publication"
                        }
                    )
            finally:
                trace_id.reset(trace_token)
                correlation_id.reset(correlation_token)

        return stats
    finally:
        db.close()


def _event_context(message: OutboxMessage, key: str) -> str:
    value = message.payload.get(key, "")
    return value if isinstance(value, str) else ""


def executar_worker(intervalo_segundos: int = 1) -> None:
    while True:
        processar_outbox()
        sleep(intervalo_segundos)


if __name__ == "__main__":
    executar_worker()
