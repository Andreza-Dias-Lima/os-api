from datetime import datetime
from typing import Protocol

from src.integrations.requester_client import RequesterClient
from src.models.idempotency_key import IdempotencyKey
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent


class OrdemServicoRepositoryPort(Protocol):
    def criar(self, ordem: OrdemServico) -> OrdemServico:
        ...

    def listar_por_solicitante(
        self,
        solicitante_id: str,
        limit: int,
        offset: int
    ) -> tuple[list[OrdemServico], int]:
        ...

    def buscar_por_id(
        self,
        ordem_id: str,
        solicitante_id: str
    ) -> OrdemServico | None:
        ...

    def atualizar_descricao(
        self,
        ordem_id: str,
        solicitante_id: str,
        expected_version: int,
        descricao: str
    ) -> OrdemServico | None:
        ...

    def excluir(self, ordem: OrdemServico) -> None:
        ...


class IdempotencyRepositoryPort(Protocol):
    def buscar_por_chave(
        self,
        solicitante_id: str,
        operacao: str,
        chave: str
    ) -> IdempotencyKey | None:
        ...

    def remover_chave_expirada(
        self,
        solicitante_id: str,
        operacao: str,
        chave: str,
        now: datetime
    ) -> None:
        ...

    def salvar(self, registro: IdempotencyKey) -> None:
        ...


class OutboxRepositoryPort(Protocol):
    def criar(self, evento: OutboxEvent) -> OutboxEvent:
        ...


class UnitOfWork(Protocol):
    def commit(self) -> None:
        ...

    def rollback(self) -> None:
        ...


class OrdemServicoUseCase(Protocol):
    def criar(
        self,
        solicitante_id: str,
        descricao: str,
        idempotency_key: str
    ) -> dict[str, object]:
        ...

    def listar(
        self,
        solicitante_id: str,
        limit: int,
        offset: int
    ) -> tuple[list[OrdemServico], int]:
        ...

    def buscar(
        self,
        ordem_id: str,
        solicitante_id: str
    ) -> OrdemServico | None:
        ...

    def atualizar(
        self,
        ordem_id: str,
        solicitante_id: str,
        expected_version: int,
        descricao: str
    ) -> OrdemServico | None:
        ...

    def excluir(self, ordem_id: str, solicitante_id: str) -> bool:
        ...
