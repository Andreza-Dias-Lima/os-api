from src.integrations.fake_requester_client import FakeRequesterClient


class FakeRepository:

    def criar(self, ordem):

        ordem.id = "ordem-123"
        ordem.version = 1

        return ordem


class FakeUnitOfWork:
    def commit(self):
        pass

    def rollback(self):
        pass


class FakeIdempotencyRepository:

    def __init__(self):
        self.registros = {}

    def buscar_por_chave(self, solicitante_id, operacao, chave):
        registro = self.registros.get((solicitante_id, operacao, chave))
        if registro is None:
            return None
        return registro

    def remover_chave_expirada(
        self,
        solicitante_id,
        operacao,
        chave,
        now
    ):
        self.registros.pop((solicitante_id, operacao, chave), None)

    def salvar(
        self,
        registro
    ):

        self.registros[
            (
                registro.solicitante_id,
                registro.operacao,
                registro.chave
            )
        ] = registro


class FakeOutboxRepository:

    def criar(
        self,
        evento
    ):

        return evento