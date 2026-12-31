from collections.abc import Callable
from datetime import UTC, datetime
from time import sleep

from sqlalchemy.orm import Session

from src.database.session import SessionLocal
from src.integrations.event_publisher import (
    ConsoleEventPublisher,
    EventPublishError,
    EventPublisher
)
from src.models.outbox_event import OutboxStatus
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
                        f"Evento {message.id} falhou na tentativa "
                        f"{message.attempt_count}; nova tentativa agendada: {error}"
                    )
                elif status == OutboxStatus.DEAD_LETTER:
                    stats["dead_lettered"] += 1
                    logger.error(
                        f"Evento {message.id} enviado para DLQ após "
                        f"{message.attempt_count} tentativas: {error}"
                    )
                else:
                    stats["lease_lost"] += 1
                    logger.warning(
                        f"Lease do evento {message.id} expirou antes de "
                        "registrar a falha"
                    )
                continue

            if repository.marcar_como_publicado(message, clock()):
                stats["published"] += 1
                logger.info(f"Evento publicado: {message.id}")
            else:
                stats["lease_lost"] += 1
                logger.warning(
                    f"Lease do evento {message.id} expirou antes de "
                    "confirmar a publicação"
                )

        return stats
    finally:
        db.close()


def executar_worker(intervalo_segundos: int = 1) -> None:
    while True:
        processar_outbox()
        sleep(intervalo_segundos)


if __name__ == "__main__":
    executar_worker()
