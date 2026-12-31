from datetime import datetime
from datetime import UTC

from sqlalchemy.exc import IntegrityError

from src.models.ordem_servico import OrdemServico

from src.models.idempotency_key import (
    IdempotencyKey
)

from src.exceptions.not_found import (
    NotFoundException
)
from src.exceptions.idempotency_conflict import (
    IdempotencyConflictException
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
        repository,
        requester_client,
        idempotency_repository,
        outbox_repository
    ):

        self.repository = repository
        self.requester_client = requester_client
        self.idempotency_repository = (
            idempotency_repository
        )
        self.outbox_repository = (
            outbox_repository
        )

    def criar(
        self,
        solicitante_id: str,
        descricao: str,
        idempotency_key: str
    ):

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

        self.repository.db.commit()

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

        from src.models.outbox_event import ( OutboxEvent )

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
            self.repository.db.commit()
        except IntegrityError:
            self.repository.db.rollback()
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
    ):
        resposta = registro.resposta
        if (
            resposta.get("solicitante_id") != solicitante_id
            or resposta.get("descricao") != descricao
        ):
            raise IdempotencyConflictException()
        return resposta

    def listar(self, solicitante_id: str):
        return self.repository.listar_por_solicitante(
            solicitante_id
        )

    def buscar(self, ordem_id: str, solicitante_id: str):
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
    ):
        return self.repository.atualizar_descricao(
            ordem_id,
            solicitante_id,
            expected_version,
            descricao
        )

    def excluir(self, ordem_id: str, solicitante_id: str) -> bool:
        ordem = self.buscar(ordem_id, solicitante_id)
        if ordem is None:
            return False

        self.repository.excluir(ordem)
        return True