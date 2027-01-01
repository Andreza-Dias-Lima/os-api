from datetime import UTC, datetime, timedelta

from src.exceptions.idempotency_conflict import IdempotencyConflictException
from src.exceptions.not_found import NotFoundException
from src.exceptions.persistence import PersistenceError
from src.integrations.requester_client import RequesterClient
from src.models.idempotency_key import IdempotencyKey
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent
from src.services.contracts import (
    IdempotencyRepositoryPort,
    OrdemServicoRepositoryPort,
    OutboxRepositoryPort,
    UnitOfWork
)
from src.observability.correlation import correlation_id, trace_id
from src.observability.logger import logger
from src.observability.tracing import inject_trace_context


CRIAR_ORDEM_OPERACAO = "POST:/ordens-servico"
IDEMPOTENCY_KEY_TTL = timedelta(hours=24)


def _utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class OrdemServicoService:
    def __init__(
        self,
        repository: OrdemServicoRepositoryPort,
        requester_client: RequesterClient,
        idempotency_repository: IdempotencyRepositoryPort,
        outbox_repository: OutboxRepositoryPort,
        unit_of_work: UnitOfWork
    ):
        self.repository = repository
        self.requester_client = requester_client
        self.idempotency_repository = idempotency_repository
        self.outbox_repository = outbox_repository
        self.unit_of_work = unit_of_work

    def criar(
        self,
        solicitante_id: str,
        descricao: str,
        idempotency_key: str
    ) -> dict[str, object]:
        now = _utc_now()
        registro_existente = self.idempotency_repository.buscar_por_chave(
            solicitante_id,
            CRIAR_ORDEM_OPERACAO,
            idempotency_key
        )
        if registro_existente and registro_existente.expira_em > now:
            return self._responder_idempotente(
                registro_existente,
                solicitante_id,
                descricao
            )

        self.idempotency_repository.remover_chave_expirada(
            solicitante_id,
            CRIAR_ORDEM_OPERACAO,
            idempotency_key,
            now
        )
        self.unit_of_work.commit()

        if not self.requester_client.exists(solicitante_id):
            raise NotFoundException()

        ordem = self.repository.criar(
            OrdemServico(
                solicitante_id=solicitante_id,
                descricao=descricao,
                status="CRIADA",
                criado_em=now
            )
        )
        logger.info("Ordem criada: %s", ordem.id)
        evento = OutboxEvent(
            event_type="ORDEM_SERVICO_CRIADA",
            payload={
                "correlation_id": correlation_id.get(),
                "trace_id": trace_id.get(),
                "trace_context": inject_trace_context(),
                "ordem_id": ordem.id,
                "solicitante_id": ordem.solicitante_id,
                "status": ordem.status
            }
        )
        self.outbox_repository.criar(evento)
        logger.info("Evento criado: %s", evento.id)

        resposta = {
            "id": ordem.id,
            "solicitante_id": ordem.solicitante_id,
            "descricao": ordem.descricao,
            "status": ordem.status,
            "version": ordem.version
        }

        registro = IdempotencyKey(
            chave=idempotency_key,
            solicitante_id=solicitante_id,
            operacao=CRIAR_ORDEM_OPERACAO,
            ordem_servico_id=ordem.id,
            resposta=resposta,
            criado_em=now,
            expira_em=now + IDEMPOTENCY_KEY_TTL
        )
        self.idempotency_repository.salvar(registro)
        try:
            self.unit_of_work.commit()
        except PersistenceError:
            self.unit_of_work.rollback()
            registro_existente = self.idempotency_repository.buscar_por_chave(
                solicitante_id,
                CRIAR_ORDEM_OPERACAO,
                idempotency_key
            )
            if (
                registro_existente is None
                or registro_existente.expira_em <= _utc_now()
            ):
                raise
            return self._responder_idempotente(
                registro_existente,
                solicitante_id,
                descricao
            )

        return resposta

    @staticmethod
    def _responder_idempotente(
        registro: IdempotencyKey,
        solicitante_id: str,
        descricao: str
    ) -> dict[str, object]:
        resposta = registro.resposta
        if (
            resposta.get("solicitante_id") != solicitante_id
            or resposta.get("descricao") != descricao
        ):
            raise IdempotencyConflictException()
        return resposta

    def listar(
        self,
        solicitante_id: str,
        limit: int,
        offset: int
    ) -> tuple[list[OrdemServico], int]:
        return self.repository.listar_por_solicitante(
            solicitante_id,
            limit,
            offset
        )

    def buscar(
        self,
        ordem_id: str,
        solicitante_id: str
    ) -> OrdemServico | None:
        return self.repository.buscar_por_id(
            ordem_id,
            solicitante_id
        )

    def atualizar(
        self,
        ordem_id: str,
        solicitante_id: str,
        expected_version: int,
        descricao: str
    ) -> OrdemServico | None:
        ordem = self.repository.atualizar_descricao(
            ordem_id,
            solicitante_id,
            expected_version,
            descricao
        )
        if ordem is not None:
            self.unit_of_work.commit()
        return ordem

    def excluir(self, ordem_id: str, solicitante_id: str) -> bool:
        ordem = self.buscar(ordem_id, solicitante_id)
        if ordem is None:
            return False

        self.repository.excluir(ordem)
        self.unit_of_work.commit()
        return True