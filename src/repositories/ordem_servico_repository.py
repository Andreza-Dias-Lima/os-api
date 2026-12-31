from sqlalchemy.orm import Session

from src.models.ordem_servico import OrdemServico


class OrdemServicoRepository:

    def __init__(self, db):
        self.db = db

    def criar(self, ordem):

        self.db.add(ordem)

        self.db.flush()

        self.db.refresh(ordem)

        return ordem

    def listar_por_solicitante(
        self,
        solicitante_id: str
    ):
        return (
            self.db.query(OrdemServico)
            .filter(OrdemServico.solicitante_id == solicitante_id)
            .order_by(OrdemServico.criado_em.desc())
            .all()
        )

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
        ordem: OrdemServico,
        descricao: str
    ):
        ordem.descricao = descricao
        self.db.commit()
        self.db.refresh(ordem)
        return ordem

    def excluir(self, ordem: OrdemServico) -> None:
        self.db.delete(ordem)
        self.db.commit()