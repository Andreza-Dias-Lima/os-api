from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.models import idempotency_key as idempotency_key_model
from src.models.idempotency_key import IdempotencyKey


def test_criado_em_e_gerado_para_cada_registro(monkeypatch):
    first_time = datetime(2026, 1, 1, tzinfo=UTC)
    second_time = first_time + timedelta(seconds=1)
    timestamps = iter((first_time, second_time))

    class Clock:
        @staticmethod
        def now(_timezone):
            return next(timestamps)

    monkeypatch.setattr(idempotency_key_model, "datetime", Clock)

    engine = create_engine("sqlite://")
    IdempotencyKey.__table__.create(engine)
    session_factory = sessionmaker(bind=engine)

    try:
        with session_factory() as session:
            first = IdempotencyKey(
                chave="first",
                solicitante_id="123",
                operacao="POST:/ordens-servico",
                ordem_servico_id="order-1",
                resposta={},
                expira_em=first_time.replace(tzinfo=None) + timedelta(hours=24)
            )
            second = IdempotencyKey(
                chave="second",
                solicitante_id="123",
                operacao="POST:/ordens-servico",
                ordem_servico_id="order-2",
                resposta={},
                expira_em=second_time.replace(tzinfo=None) + timedelta(hours=24)
            )
            session.add_all((first, second))
            session.flush()

            assert first.criado_em == first_time
            assert second.criado_em == second_time
    finally:
        engine.dispose()
