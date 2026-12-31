from fastapi import Depends
from sqlalchemy.orm import Session

from src.database.contracts import DatabaseHealthCheck
from src.database.dependencies import get_db
from src.database.health_check import SQLAlchemyDatabaseHealthCheck
from src.database.session import engine
from src.database.unit_of_work import SQLAlchemyUnitOfWork
from src.integrations.fake_requester_client import FakeRequesterClient
from src.integrations.requester_client import RequesterClient
from src.repositories.idempotency_repository import IdempotencyRepository
from src.repositories.ordem_servico_repository import OrdemServicoRepository
from src.repositories.outbox_repository import OutboxRepository
from src.services.contracts import OrdemServicoUseCase
from src.services.ordem_servico_service import OrdemServicoService


def get_requester_client() -> RequesterClient:
    return FakeRequesterClient()


def get_ordem_servico_service(
    db: Session = Depends(get_db)
) -> OrdemServicoUseCase:
    return OrdemServicoService(
        repository=OrdemServicoRepository(db),
        requester_client=get_requester_client(),
        idempotency_repository=IdempotencyRepository(db),
        outbox_repository=OutboxRepository(db),
        unit_of_work=SQLAlchemyUnitOfWork(db)
    )


def get_database_health_check() -> DatabaseHealthCheck:
    return SQLAlchemyDatabaseHealthCheck(engine)
