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

    def buscar_por_chave(
        self,
        chave
    ):

        return self.registros.get(
            chave
        )

    def salvar(
        self,
        registro
    ):

        self.registros[
            registro.chave
        ] = registro


class FakeOutboxRepository:

    def criar(
        self,
        evento
    ):

        return evento