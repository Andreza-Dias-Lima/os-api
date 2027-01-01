import uuid

from datetime import datetime
from datetime import UTC

from sqlalchemy import DateTime, JSON, String, UniqueConstraint

from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column

from src.database.base import Base


class IdempotencyKey(Base):

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint(
            "solicitante_id",
            "operacao",
            "chave",
            name="uq_idempotency_scope_key"
        ),
    )

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )

    chave: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    solicitante_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    operacao: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    ordem_servico_id: Mapped[str] = mapped_column(
        String
    )

    resposta: Mapped[dict] = mapped_column(
        JSON
    )

    criado_em: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC)
    )

    expira_em: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False
    )