from sqlalchemy import update
from sqlalchemy.orm import Session

from src.exceptions.concurrent_update import ConcurrentUpdateException
from src.models.ordem_servico import OrdemServico


class OrdemServicoRepository:

    def __init__(self, db: Session):
        self.db = db

    def criar(self, ordem: OrdemServico) -> OrdemServico:

        self.db.add(ordem)

        self.db.flush()

        self.db.refresh(ordem)

        return ordem

    def listar_por_solicitante(
        self,
        solicitante_id: str,
        limit: int,
        offset: int
    ) -> tuple[list[OrdemServico], int]:
        query = self.db.query(OrdemServico).filter(
            OrdemServico.solicitante_id == solicitante_id
        )
        total = query.count()
        orders = (
            query
            .order_by(
                OrdemServico.criado_em.desc(),
                OrdemServico.id.desc()
            )
            .offset(offset)
            .limit(limit)
            .all()
        )
        return orders, total

    def buscar_por_id(
        self,
        ordem_id: str,
        solicitante_id: str
    ):
        return (
            self.db.query(OrdemServico)
            .filter(
                OrdemServico.id == ordem_id,
                OrdemServico.solicitante_id == solicitante_id
            )
            .first()
        )

    def atualizar_descricao(
        self,
        ordem_id: str,
        solicitante_id: str,
        expected_version: int,
        descricao: str
    ):
        result = self.db.execute(
            update(OrdemServico)
            .where(
                OrdemServico.id == ordem_id,
                OrdemServico.solicitante_id == solicitante_id,
                OrdemServico.version == expected_version
            )
            .values(
                descricao=descricao,
                version=OrdemServico.version + 1
            )
        )

        if result.rowcount == 0:
            self.db.rollback()
            if self.buscar_por_id(ordem_id, solicitante_id) is None:
                return None
            raise ConcurrentUpdateException()

        return self.buscar_por_id(ordem_id, solicitante_id)

    def excluir(self, ordem: OrdemServico) -> None:
        self.db.delete(ordem)