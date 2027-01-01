import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, func, or_, update
from sqlalchemy.orm import Session

from src.models.dead_letter_event import DeadLetterEvent
from src.models.outbox_event import OutboxEvent, OutboxStatus
from src.integrations.event_message import OutboxMessage
from src.workers.contracts import OutboxQueueSnapshot


class OutboxRepository:

    def __init__(self, db: Session):
        self.db = db

    def close(self) -> None:
        self.db.close()

    def criar(self, evento: OutboxEvent) -> OutboxEvent:
        self.db.add(evento)
        return evento

    def buscar_por_id(self, event_id: str) -> OutboxEvent | None:
        return self.db.get(OutboxEvent, event_id)

    def listar_dead_letters(self, limit: int = 100) -> list[DeadLetterEvent]:
        return (
            self.db.query(DeadLetterEvent)
            .order_by(DeadLetterEvent.dead_lettered_at)
            .limit(limit)
            .all()
        )

    def queue_snapshot(self) -> OutboxQueueSnapshot:
        counts_by_status = dict(
            self.db.query(
                OutboxEvent.status,
                func.count(OutboxEvent.id)
            )
            .group_by(OutboxEvent.status)
            .all()
        )
        oldest_pending_at = (
            self.db.query(func.min(OutboxEvent.created_at))
            .filter(
                OutboxEvent.status.in_(
                    (
                        OutboxStatus.PENDING,
                        OutboxStatus.PROCESSING,
                        OutboxStatus.RETRY_WAIT
                    )
                )
            )
            .scalar()
        )
        return OutboxQueueSnapshot(counts_by_status, oldest_pending_at)

    def reivindicar_disponiveis(
        self,
        now: datetime,
        limit: int,
        lease_seconds: int,
        max_attempts: int
    ) -> tuple[list[OutboxMessage], int, int]:
        stale_before = now - timedelta(seconds=lease_seconds)
        exhausted_processing = and_(
            OutboxEvent.status == OutboxStatus.PROCESSING,
            OutboxEvent.processing_started_at <= stale_before,
            OutboxEvent.attempt_count >= max_attempts
        )
        exhausted = (
            self.db.query(OutboxEvent)
            .filter(exhausted_processing)
            .order_by(OutboxEvent.processing_started_at, OutboxEvent.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
            .all()
        )
        for event in exhausted:
            error = "Worker lease expired after maximum attempts"
            event.status = OutboxStatus.DEAD_LETTER
            event.dead_lettered_at = now
            event.processing_started_at = None
            event.processing_token = None
            event.next_attempt_at = None
            event.last_error = error
            self._copiar_para_dlq(event, now, error)

        remaining = limit - len(exhausted)
        if remaining == 0:
            self.db.commit()
            return [], len(exhausted), len(exhausted)

        retryable = and_(
            OutboxEvent.status.in_(
                (OutboxStatus.PENDING, OutboxStatus.RETRY_WAIT)
            ),
            or_(
                OutboxEvent.next_attempt_at.is_(None),
                OutboxEvent.next_attempt_at <= now
            )
        )
        expired_processing = and_(
            OutboxEvent.status == OutboxStatus.PROCESSING,
            OutboxEvent.processing_started_at <= stale_before,
            OutboxEvent.attempt_count < max_attempts
        )
        events = (
            self.db.query(OutboxEvent)
            .filter(or_(retryable, expired_processing))
            .order_by(OutboxEvent.created_at, OutboxEvent.id)
            .limit(remaining)
            .with_for_update(skip_locked=True)
            .all()
        )

        expired_lease_count = len(exhausted) + sum(
            event.status == OutboxStatus.PROCESSING
            for event in events
        )
        messages = []
        for event in events:
            token = str(uuid.uuid4())
            event.status = OutboxStatus.PROCESSING
            event.attempt_count += 1
            event.processing_started_at = now
            event.processing_token = token
            messages.append(
                OutboxMessage(
                    id=event.id,
                    event_type=event.event_type,
                    payload=dict(event.payload),
                    attempt_count=event.attempt_count,
                    processing_token=token,
                    created_at=event.created_at
                )
            )

        self.db.commit()
        return messages, len(exhausted), expired_lease_count

    def _copiar_para_dlq(
        self,
        event: OutboxEvent | OutboxMessage,
        dead_lettered_at: datetime,
        error: str
    ) -> None:
        self.db.add(
            DeadLetterEvent(
                event_id=event.id,
                event_type=event.event_type,
                payload=dict(event.payload),
                attempt_count=event.attempt_count,
                last_error=error[:4000],
                original_created_at=event.created_at,
                dead_lettered_at=dead_lettered_at
            )
        )

    def marcar_como_publicado(
        self,
        message: OutboxMessage,
        published_at: datetime
    ) -> bool:
        result = self.db.execute(
            update(OutboxEvent)
            .where(
                OutboxEvent.id == message.id,
                OutboxEvent.status == OutboxStatus.PROCESSING,
                OutboxEvent.processing_token == message.processing_token
            )
            .values(
                status=OutboxStatus.PUBLISHED,
                published=True,
                published_at=published_at,
                next_attempt_at=None,
                processing_started_at=None,
                processing_token=None,
                last_error=None
            )
        )
        if result.rowcount != 1:
            self.db.rollback()
            return False

        self.db.commit()
        return True

    def registrar_falha(
        self,
        message: OutboxMessage,
        error: str,
        failed_at: datetime,
        max_attempts: int,
        base_delay_seconds: int,
        max_delay_seconds: int,
        retryable: bool
    ) -> str | None:
        last_error = error[:4000]
        if not retryable or message.attempt_count >= max_attempts:
            result = self.db.execute(
                update(OutboxEvent)
                .where(
                    OutboxEvent.id == message.id,
                    OutboxEvent.status == OutboxStatus.PROCESSING,
                    OutboxEvent.processing_token == message.processing_token
                )
                .values(
                    status=OutboxStatus.DEAD_LETTER,
                    dead_lettered_at=failed_at,
                    processing_started_at=None,
                    processing_token=None,
                    next_attempt_at=None,
                    last_error=last_error
                )
            )
            if result.rowcount != 1:
                self.db.rollback()
                return None

            self._copiar_para_dlq(
                message,
                failed_at,
                last_error
            )
            self.db.commit()
            return OutboxStatus.DEAD_LETTER

        delay_seconds = min(
            base_delay_seconds * 2 ** (message.attempt_count - 1),
            max_delay_seconds
        )
        result = self.db.execute(
            update(OutboxEvent)
            .where(
                OutboxEvent.id == message.id,
                OutboxEvent.status == OutboxStatus.PROCESSING,
                OutboxEvent.processing_token == message.processing_token
            )
            .values(
                status=OutboxStatus.RETRY_WAIT,
                next_attempt_at=failed_at + timedelta(seconds=delay_seconds),
                processing_started_at=None,
                processing_token=None,
                last_error=last_error
            )
        )
        if result.rowcount != 1:
            self.db.rollback()
            return None

        self.db.commit()
        return OutboxStatus.RETRY_WAIT
