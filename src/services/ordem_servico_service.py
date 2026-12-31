from datetime import datetime
from datetime import UTC

from src.models.ordem_servico import OrdemServico

from src.models.idempotency_key import (
    IdempotencyKey
)
from src.models.outbox_event import OutboxEvent

from src.exceptions.not_found import (
    NotFoundException
)
from src.exceptions.idempotency_conflict import (
    IdempotencyConflictException
)
from src.exceptions.persistence import PersistenceError
from src.services.contracts import (
    IdempotencyRepositoryPort,
    OrdemServicoRepositoryPort,
    OutboxRepositoryPort,
    RequesterClient,
    UnitOfWork
)

from src.observability.logger import (
    logger
)

from src.observability.correlation import (
    correlation_id,
    trace_id
)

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
        self.idempotency_repository = (
            idempotency_repository
        )
        self.outbox_repository = (
            outbox_repository
        )
        self.unit_of_work = unit_of_work

    def criar(
        self,
        solicitante_id: str,
        descricao: str,
        idempotency_key: str
    ) -> dict[str, object]:

        # Verifica se a requisição já foi processada
        registro_existente = (
            self.idempotency_repository
            .buscar_por_chave(
                idempotency_key
            )
        )

        if registro_existente:
            return self._responder_idempotente(
                registro_existente,
                solicitante_id,
                descricao
            )

        self.unit_of_work.commit()

        # Valida solicitante
        if not self.requester_client.exists(
            solicitante_id
        ):
            raise NotFoundException()

        # Cria a ordem
        ordem = OrdemServico(
            solicitante_id=solicitante_id,
            descricao=descricao,
            status="CRIADA",
            criado_em=datetime.now(UTC)
        )

        ordem = self.repository.criar(
            ordem
        )

        logger.info(
            f"Ordem criada: {ordem.id}"
        )

        # Cria evento de outbox
        evento = OutboxEvent(
            event_type="ORDEM_SERVICO_CRIADA",
            payload={
                "correlation_id": correlation_id.get(),
                "trace_id": trace_id.get(),
                "ordem_id": ordem.id,
                "solicitante_id": ordem.solicitante_id,
                "status": ordem.status
                }
            )

        self.outbox_repository.criar( evento )

        logger.info(
            f"Evento criado: "
            f"{evento.id}"
        )

        # Monta resposta
        resposta = {
            "id": ordem.id,
            "solicitante_id": ordem.solicitante_id,
            "descricao": ordem.descricao,
            "status": ordem.status,
            "version": ordem.version
        }

        # Registra chave de idempotência
        registro = IdempotencyKey(
            chave=idempotency_key,
            ordem_servico_id=ordem.id,
            resposta=resposta
        )

        self.idempotency_repository.salvar(
            registro
        )

        # Persistência da chave
        try:
            self.unit_of_work.commit()
        except PersistenceError:
            self.unit_of_work.rollback()
            registro_existente = (
                self.idempotency_repository.buscar_por_chave(
                    idempotency_key
                )
            )
            if registro_existente is None:
                raise
            return self._responder_idempotente(
                registro_existente,
                solicitante_id,
                descricao
            )

        return resposta

    @staticmethod
    def _responder_idempotente(
        registro,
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

    def listar(self, solicitante_id: str) -> list[OrdemServico]:
        return self.repository.listar_por_solicitante(
            solicitante_id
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