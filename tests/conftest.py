from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.core.config import settings
from src.database.base import Base
from src.database.dependencies import get_db
from src.main import app
from src.models.idempotency_key import IdempotencyKey
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent
from src.models.dead_letter_event import DeadLetterEvent
from src.models.processed_event import ProcessedEvent


TEST_JWT_SECRET = "test-secret-key-that-is-at-least-32-bytes"


def create_access_token(solicitante_id: str) -> str:
    return jwt.encode(
        {
            "sub": solicitante_id,
            "exp": datetime.now(UTC) + timedelta(minutes=5)
        },
        TEST_JWT_SECRET,
        algorithm="HS256"
    )


@pytest.fixture
def test_session_factory(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'api-test.db').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30}
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine)
    yield test_session
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(monkeypatch, test_session_factory):

    def override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(settings, "jwt_secret_key", TEST_JWT_SECRET)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()