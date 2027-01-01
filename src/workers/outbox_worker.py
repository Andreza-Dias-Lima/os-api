from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter, sleep

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from src.integrations.event_message import OutboxMessage
from src.integrations.event_publisher import (
    EventPublishError,
    EventPublisher,
    PermanentEventPublishError
)
from src.models.outbox_event import OutboxStatus
from src.observability.correlation import correlation_id, trace_id
from src.observability.logger import logger
from src.observability.metrics import (
    observe_outbox_event_processing,
    record_dead_lettered,
    record_expired_leases,
    record_outbox_publish_failure,
    record_outbox_publish_outcome,
    record_outbox_queue,
    record_worker_heartbeat,
    record_worker_iteration,
    start_worker_metrics_server
)
from src.observability.tracing import extract_trace_context
from src.workers.contracts import OutboxRepositoryFactory


MAX_ATTEMPTS = 5
BASE_RETRY_SECONDS = 1
MAX_RETRY_SECONDS = 60
PROCESSING_LEASE_SECONDS = 300
BATCH_SIZE = 100


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def processar_outbox(
    publisher: EventPublisher,
    repository_factory: OutboxRepositoryFactory,
    clock: Callable[[], datetime] = _utc_now
) -> dict[str, int]:
    repository = repository_factory()
    stats = {
        "published": 0,
        "retry_wait": 0,
        "dead_lettered": 0,
        "lease_lost": 0
    }

    try:
        messages, recovered_to_dlq, expired_leases = (
            repository.reivindicar_disponiveis(
                now=clock(),
                limit=BATCH_SIZE,
                lease_seconds=PROCESSING_LEASE_SECONDS,
                max_attempts=MAX_ATTEMPTS
            )
        )
        stats["dead_lettered"] = recovered_to_dlq
        record_dead_lettered(recovered_to_dlq)
        record_expired_leases(expired_leases)

        for message in messages:
            correlation_token = correlation_id.set(
                _event_context(message, "correlation_id")
            )
            trace_token = trace_id.set(_event_context(message, "trace_id"))
            started_at = perf_counter()
            try:
                with trace.get_tracer(__name__).start_as_current_span(
                    "outbox.publish",
                    context=extract_trace_context(message.payload),
                    kind=SpanKind.PRODUCER,
                    attributes={
                        "messaging.message.id": message.id,
                        "messaging.destination.name": message.event_type
                    }
                ) as span:
                    try:
                        publisher.publish(message)
                    except EventPublishError as error:
                        span.record_exception(error)
                        span.set_status(
                            Status(StatusCode.ERROR, type(error).__name__)
                        )
                        record_outbox_publish_failure(
                            message.event_type,
                            type(error).__name__
                        )
                        status = repository.registrar_falha(
                            message=message,
                            error=str(error),
                            failed_at=clock(),
                            max_attempts=MAX_ATTEMPTS,
                            base_delay_seconds=BASE_RETRY_SECONDS,
                            max_delay_seconds=MAX_RETRY_SECONDS,
                            retryable=not isinstance(
                                error,
                                PermanentEventPublishError
                            )
                        )
                        if status == OutboxStatus.RETRY_WAIT:
                            stats["retry_wait"] += 1
                            record_outbox_publish_outcome(
                                message.event_type,
                                OutboxStatus.RETRY_WAIT
                            )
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
                            record_dead_lettered()
                            record_outbox_publish_outcome(
                                message.event_type,
                                OutboxStatus.DEAD_LETTER
                            )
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
                            record_outbox_publish_outcome(
                                message.event_type,
                                "lease_lost"
                            )
                            logger.warning(
                                "outbox_lease_lost",
                                extra={
                                    "event_id": message.id,
                                    "operation": "record_failure"
                                }
                            )
                        continue
                    except Exception as error:
                        record_outbox_publish_failure(
                            message.event_type,
                            type(error).__name__
                        )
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
                        record_outbox_publish_outcome(
                            message.event_type,
                            OutboxStatus.PUBLISHED
                        )
                        logger.info(
                            "outbox_event_published",
                            extra={"event_id": message.id}
                        )
                    else:
                        stats["lease_lost"] += 1
                        record_outbox_publish_outcome(
                            message.event_type,
                            "lease_lost"
                        )
                        logger.warning(
                            "outbox_lease_lost",
                            extra={
                                "event_id": message.id,
                                "operation": "confirm_publication"
                            }
                        )
            finally:
                observe_outbox_event_processing(
                    message.event_type,
                    perf_counter() - started_at
                )
                trace_id.reset(trace_token)
                correlation_id.reset(correlation_token)

        snapshot = repository.queue_snapshot()
        record_outbox_queue(
            snapshot.counts_by_status,
            snapshot.oldest_pending_at,
            clock()
        )

        return stats
    finally:
        repository.close()


def _event_context(message: OutboxMessage, key: str) -> str:
    value = message.payload.get(key, "")
    return value if isinstance(value, str) else ""


def executar_worker(
    publisher: EventPublisher,
    repository_factory: OutboxRepositoryFactory,
    intervalo_segundos: int = 1
) -> None:
    while True:
        try:
            processar_outbox(publisher, repository_factory)
        except Exception:
            record_worker_iteration("error")
            logger.exception("outbox_worker_iteration_failed")
            raise
        record_worker_iteration("success")
        record_worker_heartbeat()
        sleep(intervalo_segundos)


if __name__ == "__main__":
    from src.core.config import settings
    from src.database.session import engine
    from src.observability.tracing import (
        configure_tracing,
        instrument_sqlalchemy
    )
    from src.workers.dependencies import (
        get_event_publisher,
        get_outbox_repository
    )

    configure_tracing("os-api-outbox-worker")
    instrument_sqlalchemy(engine)
    start_worker_metrics_server(settings.worker_metrics_port)
    executar_worker(
        publisher=get_event_publisher(),
        repository_factory=get_outbox_repository
    )
