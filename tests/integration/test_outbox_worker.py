from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.database.base import Base
from src.integrations.event_consumer import EventConsumer
from src.integrations.event_message import OutboxMessage
from src.integrations.event_publisher import (
    EventPublishError,
    PermanentEventPublishError
)
from src.models.dead_letter_event import DeadLetterEvent
from src.models.outbox_event import OutboxEvent, OutboxStatus
from src.models.processed_event import ProcessedEvent
from src.repositories.outbox_repository import OutboxRepository
from src.workers.outbox_worker import (
    MAX_ATTEMPTS,
    PROCESSING_LEASE_SECONDS,
    processar_outbox
)


@pytest.fixture
def session_factory(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'outbox-test.db').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    yield factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def create_event(session_factory, context=None) -> str:
    with session_factory() as db:
        payload = {"order_id": "order-123"}
        if context:
            payload.update(context)
        event = OutboxEvent(
            event_type="OS_CREATED",
            payload=payload
        )
        db.add(event)
        db.commit()
        return event.id


def load_event(session_factory, event_id):
    with session_factory() as db:
        return db.get(OutboxEvent, event_id)


def repository_factory(session_factory):
    return lambda: OutboxRepository(session_factory())


class FailsOncePublisher:
    def __init__(self):
        self.calls = 0

    def publish(self, event):
        self.calls += 1
        if self.calls == 1:
            raise EventPublishError("broker indisponível")


class UnavailablePublisher:
    def publish(self, event):
        raise EventPublishError("broker indisponível")


class InvalidEventPublisher:
    def publish(self, event):
        raise PermanentEventPublishError("payload incompatível")


class CrashingPublisher:
    def publish(self, event):
        raise RuntimeError("unexpected publisher failure")


def test_indisponibilidade_transitoria_recupera_publicacao(
    session_factory,
    caplog
):
    correlation = "outbox-correlation-123"
    trace = "abcdef1234567890abcdef1234567890"
    event_id = create_event(
        session_factory,
        {"correlation_id": correlation, "trace_id": trace}
    )
    current_time = [datetime(2026, 12, 30, 12, 0, 0)]
    clock = lambda: current_time[0]
    publisher = FailsOncePublisher()
    create_repository = repository_factory(session_factory)

    first_run = processar_outbox(publisher, create_repository, clock)
    event = load_event(session_factory, event_id)
    failure_log = next(
        record for record in caplog.records
        if record.getMessage() == "outbox_publish_failed"
        and getattr(record, "correlation_id", None) == correlation
    )

    assert first_run["retry_wait"] == 1
    assert failure_log.trace_id == trace
    assert failure_log.error_type == "EventPublishError"
    assert event.status == OutboxStatus.RETRY_WAIT
    assert event.attempt_count == 1
    assert event.next_attempt_at == current_time[0] + timedelta(seconds=1)
    assert event.last_error == "broker indisponível"

    current_time[0] = event.next_attempt_at
    second_run = processar_outbox(publisher, create_repository, clock)
    event = load_event(session_factory, event_id)

    assert second_run["published"] == 1
    assert event.status == OutboxStatus.PUBLISHED
    assert event.published is True
    assert event.attempt_count == 2
    assert event.next_attempt_at is None
    assert event.published_at == current_time[0]


def test_falhas_persistentes_encaminham_evento_para_dlq(session_factory):
    event_id = create_event(session_factory)
    current_time = [datetime(2026, 12, 30, 12, 0, 0)]
    clock = lambda: current_time[0]
    create_repository = repository_factory(session_factory)

    for attempt in range(MAX_ATTEMPTS):
        result = processar_outbox(
            UnavailablePublisher(),
            create_repository,
            clock
        )
        event = load_event(session_factory, event_id)

        if attempt < MAX_ATTEMPTS - 1:
            assert result["retry_wait"] == 1
            assert event.status == OutboxStatus.RETRY_WAIT
            expected_delay = min(2 ** attempt, 60)
            assert (
                event.next_attempt_at - current_time[0]
            ).total_seconds() == expected_delay
            current_time[0] = event.next_attempt_at

    event = load_event(session_factory, event_id)
    with session_factory() as db:
        dead_letter = db.get(DeadLetterEvent, event_id)

    assert result["dead_lettered"] == 1
    assert event.status == OutboxStatus.DEAD_LETTER
    assert event.attempt_count == MAX_ATTEMPTS
    assert event.published is False
    assert dead_letter is not None
    assert dead_letter.last_error == "broker indisponível"
    assert dead_letter.attempt_count == MAX_ATTEMPTS
    with session_factory() as db:
        assert [item.event_id for item in OutboxRepository(db).listar_dead_letters()] == [
            event_id
        ]


def test_falha_permanente_vai_direto_para_dlq(session_factory):
    event_id = create_event(session_factory)
    result = processar_outbox(
        InvalidEventPublisher(),
        repository_factory(session_factory)
    )

    event = load_event(session_factory, event_id)
    assert result["dead_lettered"] == 1
    assert result["retry_wait"] == 0
    assert event.status == OutboxStatus.DEAD_LETTER
    assert event.attempt_count == 1
    assert event.last_error == "payload incompatível"


def test_falha_inesperada_e_logada_e_deixa_lease_para_recuperacao(
    session_factory,
    caplog
):
    correlation = "outbox-unexpected-error"
    trace = "1234567890abcdef1234567890abcdef"
    event_id = create_event(
        session_factory,
        {"correlation_id": correlation, "trace_id": trace}
    )
    create_repository = repository_factory(session_factory)

    with pytest.raises(RuntimeError, match="unexpected publisher failure"):
        processar_outbox(CrashingPublisher(), create_repository)

    event = load_event(session_factory, event_id)
    record = next(
        item for item in caplog.records
        if item.getMessage() == "outbox_publish_unexpected_failure"
        and getattr(item, "correlation_id", None) == correlation
    )
    assert record.trace_id == trace
    assert record.error_type == "RuntimeError"
    assert event.status == OutboxStatus.PROCESSING
    assert event.attempt_count == 1


def test_consumidor_processa_o_mesmo_evento_apenas_uma_vez(session_factory):
    now = datetime(2026, 12, 30, 12, 0, 0)
    message = OutboxMessage(
        id="event-123",
        event_type="OS_CREATED",
        payload={"order_id": "order-123"},
        attempt_count=1,
        processing_token="claim-123",
        created_at=now
    )
    handled = []

    consumer = EventConsumer(
        session_factory,
        lambda event, session: handled.append(event.id)
    )
    assert consumer.consume(message) is True
    assert consumer.consume(message) is False

    assert handled == ["event-123"]
    with session_factory() as db:
        assert db.get(ProcessedEvent, "event-123") is not None


def test_consumidor_deduplica_entregas_concorrentes(session_factory):
    now = datetime(2026, 12, 30, 12, 0, 0)
    message = OutboxMessage(
        id="event-concurrent",
        event_type="OS_CREATED",
        payload={"order_id": "order-789"},
        attempt_count=1,
        processing_token="claim-concurrent",
        created_at=now
    )
    barrier = Barrier(2)
    handled = []

    def consume():
        barrier.wait(timeout=10)
        return EventConsumer(
            session_factory,
            lambda event, session: handled.append(event.id)
        ).consume(message)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: consume(), range(2)))

    assert sorted(results) == [False, True]
    assert handled == ["event-concurrent"]


def test_falha_no_handler_nao_marca_evento_como_processado(session_factory):
    now = datetime(2026, 12, 30, 12, 0, 0)
    message = OutboxMessage(
        id="event-retry",
        event_type="OS_CREATED",
        payload={"order_id": "order-456"},
        attempt_count=1,
        processing_token="claim-retry",
        created_at=now
    )

    def failing_handler(event, session):
        raise RuntimeError("falha no processamento")

    consumer = EventConsumer(session_factory, failing_handler)
    with pytest.raises(RuntimeError, match="falha no processamento"):
        consumer.consume(message)
    with session_factory() as db:
        assert db.get(ProcessedEvent, message.id) is None

    consumer = EventConsumer(
        session_factory,
        lambda event, session: None
    )
    assert consumer.consume(message) is True


def test_worker_recupera_lease_expirado_sem_exceder_tentativas(
    session_factory
):
    event_id = create_event(session_factory)
    now = datetime(2026, 12, 30, 12, 0, 0)
    with session_factory() as db:
        event = db.get(OutboxEvent, event_id)
        event.status = OutboxStatus.PROCESSING
        event.attempt_count = 1
        event.processing_started_at = now - timedelta(
            seconds=PROCESSING_LEASE_SECONDS + 1
        )
        event.processing_token = "expired-claim"
        db.commit()

    publisher = FailsOncePublisher()
    result = processar_outbox(
        publisher,
        repository_factory(session_factory),
        lambda: now
    )
    event = load_event(session_factory, event_id)

    assert result["retry_wait"] == 1
    assert publisher.calls == 1
    assert event.status == OutboxStatus.RETRY_WAIT
    assert event.attempt_count == 2


def test_lease_expirado_no_limite_de_tentativas_vai_para_dlq(
    session_factory
):
    event_id = create_event(session_factory)
    now = datetime(2026, 12, 30, 12, 0, 0)
    with session_factory() as db:
        event = db.get(OutboxEvent, event_id)
        event.status = OutboxStatus.PROCESSING
        event.attempt_count = MAX_ATTEMPTS
        event.processing_started_at = now - timedelta(
            seconds=PROCESSING_LEASE_SECONDS + 1
        )
        event.processing_token = "last-claim"
        db.commit()

    publisher = UnavailablePublisher()
    result = processar_outbox(
        publisher,
        repository_factory(session_factory),
        lambda: now
    )
    event = load_event(session_factory, event_id)

    assert result["dead_lettered"] == 1
    assert event.status == OutboxStatus.DEAD_LETTER
    assert event.attempt_count == MAX_ATTEMPTS


def test_snapshot_da_fila_contabiliza_status_e_eventos_pendentes(
    session_factory
):
    created_at = datetime(2026, 12, 30, 12, 0, 0)
    events = [
        (OutboxStatus.PENDING, created_at),
        (OutboxStatus.RETRY_WAIT, created_at + timedelta(minutes=1)),
        (OutboxStatus.PROCESSING, created_at + timedelta(minutes=2)),
        (OutboxStatus.PUBLISHED, created_at - timedelta(minutes=2)),
        (OutboxStatus.DEAD_LETTER, created_at - timedelta(minutes=3))
    ]
    with session_factory() as db:
        db.add_all(
            OutboxEvent(
                event_type="OS_CREATED",
                payload={},
                status=status,
                created_at=event_created_at
            )
            for status, event_created_at in events
        )
        db.commit()

        snapshot = OutboxRepository(db).queue_snapshot()

    assert snapshot.counts_by_status == {
        OutboxStatus.PENDING: 1,
        OutboxStatus.RETRY_WAIT: 1,
        OutboxStatus.PROCESSING: 1,
        OutboxStatus.PUBLISHED: 1,
        OutboxStatus.DEAD_LETTER: 1
    }
    assert snapshot.oldest_pending_at == created_at


def test_repositorio_informa_leases_expirados_recuperados(
    session_factory
):
    event_id = create_event(session_factory)
    now = datetime(2026, 12, 30, 12, 0, 0)
    with session_factory() as db:
        event = db.get(OutboxEvent, event_id)
        event.status = OutboxStatus.PROCESSING
        event.attempt_count = 1
        event.processing_started_at = now - timedelta(
            seconds=PROCESSING_LEASE_SECONDS + 1
        )
        event.processing_token = "expired-claim"
        db.commit()

    with session_factory() as db:
        messages, recovered_to_dlq, expired_leases = (
            OutboxRepository(db).reivindicar_disponiveis(
                now=now,
                limit=100,
                lease_seconds=PROCESSING_LEASE_SECONDS,
                max_attempts=MAX_ATTEMPTS
            )
        )

    assert len(messages) == 1
    assert recovered_to_dlq == 0
    assert expired_leases == 1
