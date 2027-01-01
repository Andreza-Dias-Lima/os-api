import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from src.database.base import Base
from src.database.unit_of_work import SQLAlchemyUnitOfWork
from src.exceptions.concurrent_update import ConcurrentUpdateException
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent
from src.repositories.ordem_servico_repository import (
    OrdemServicoRepository
)
from src.repositories.outbox_repository import OutboxRepository


@pytest.fixture(scope="module")
def postgres_session_factory():
    database_url = os.getenv("TEST_POSTGRESQL_URL")
    if not database_url:
        pytest.skip("Set TEST_POSTGRESQL_URL to run PostgreSQL concurrency tests")

    database_name = make_url(database_url).database
    if not database_name or not database_name.endswith("_test"):
        pytest.fail("TEST_POSTGRESQL_URL must point to a database ending in _test")

    engine = create_engine(database_url, pool_size=5, max_overflow=0)
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_postgres_claims_an_outbox_event_once_concurrently(
    postgres_session_factory
):
    now = datetime.now(UTC).replace(tzinfo=None)
    with postgres_session_factory() as db:
        event = OutboxEvent(
            event_type="OS_CREATED",
            payload={"order_id": "pg-order"}
        )
        db.add(event)
        db.commit()
        event_id = event.id

    barrier = Barrier(2)

    def claim():
        with postgres_session_factory() as db:
            barrier.wait(timeout=10)
            return OutboxRepository(db).reivindicar_disponiveis(
                now=now,
                limit=1,
                lease_seconds=300,
                max_attempts=5
            )[0]

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: claim(), range(2)))

    claimed_ids = [message.id for messages in results for message in messages]
    assert claimed_ids == [event_id]


def test_postgres_rejects_stale_concurrent_order_update(
    postgres_session_factory
):
    with postgres_session_factory() as db:
        order = OrdemServico(
            solicitante_id="pg-test",
            descricao="Initial description",
            status="CRIADA"
        )
        db.add(order)
        db.commit()
        order_id = order.id

    barrier = Barrier(2)

    def update(description):
        with postgres_session_factory() as db:
            barrier.wait(timeout=10)
            repository = OrdemServicoRepository(db)
            try:
                result = repository.atualizar_descricao(
                    order_id,
                    "pg-test",
                    expected_version=1,
                    descricao=description
                )
                if result is None:
                    return "missing"
                SQLAlchemyUnitOfWork(db).commit()
                return "updated"
            except ConcurrentUpdateException:
                return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(update, ("Update A", "Update B")))

    assert sorted(results) == ["conflict", "updated"]
