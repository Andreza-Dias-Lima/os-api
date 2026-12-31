from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.config import settings
from src.database.base import Base
from src.database.dependencies import get_db
from src.main import app
from src.models.idempotency_key import IdempotencyKey
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent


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
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine)

    def override_get_db():
        db = test_session()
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
        Base.metadata.drop_all(engine)
        engine.dispose()