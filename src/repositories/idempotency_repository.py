from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.models.idempotency_key import (
    IdempotencyKey
)


class IdempotencyRepository:

    def __init__(
        self,
        db: Session
    ):
        self.db = db

    def buscar_por_chave(
        self,
        solicitante_id: str,
        operacao: str,
        chave: str
    ) -> IdempotencyKey | None:
        return (
            self.db.query(
                IdempotencyKey
            )
            .filter(
                IdempotencyKey.solicitante_id == solicitante_id,
                IdempotencyKey.operacao == operacao,
                IdempotencyKey.chave == chave
            )
            .first()
        )

    def remover_chave_expirada(
        self,
        solicitante_id: str,
        operacao: str,
        chave: str,
        now: datetime
    ) -> None:
        self.db.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.solicitante_id == solicitante_id,
                IdempotencyKey.operacao == operacao,
                IdempotencyKey.chave == chave,
                IdempotencyKey.expira_em <= now
            )
        )

    def remover_expiradas(self, now: datetime, limit: int) -> int:
        if limit < 1:
            raise ValueError("limit precisa ser maior que zero")

        expired_ids = (
            select(IdempotencyKey.id)
            .where(IdempotencyKey.expira_em <= now)
            .order_by(IdempotencyKey.expira_em, IdempotencyKey.id)
            .limit(limit)
        )
        result = self.db.execute(
            delete(IdempotencyKey).where(
                IdempotencyKey.id.in_(expired_ids)
            )
        )
        return max(result.rowcount or 0, 0)

    def salvar(
        self,
        registro: IdempotencyKey
    ) -> None:
        self.db.add(registro)