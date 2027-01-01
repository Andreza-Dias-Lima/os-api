from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.integrations.event_message import OutboxMessage


@dataclass(frozen=True)
class OutboxQueueSnapshot:
    counts_by_status: dict[str, int]
    oldest_pending_at: datetime | None


class OutboxProcessingRepository(Protocol):
    def reivindicar_disponiveis(
        self,
        now: datetime,
        limit: int,
        lease_seconds: int,
        max_attempts: int
    ) -> tuple[list[OutboxMessage], int, int]:
        ...

    def queue_snapshot(self) -> OutboxQueueSnapshot:
        ...

    def marcar_como_publicado(
        self,
        message: OutboxMessage,
        published_at: datetime
    ) -> bool:
        ...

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
        ...

    def close(self) -> None:
        ...


class OutboxRepositoryFactory(Protocol):
    def __call__(self) -> OutboxProcessingRepository:
        ...
