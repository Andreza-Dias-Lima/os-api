from fastapi import FastAPI
from fastapi.responses import Response
from sqlalchemy import text

from src.api.ordem_servico import router
from src.exceptions.concurrent_update import (
    ConcurrentUpdateException
)
from src.exceptions.idempotency_conflict import (
    IdempotencyConflictException
)
from src.exceptions.not_found import (
    NotFoundException
)
from src.database.session import engine
from src.middlewares.exception_handler import (
    chave_idempotente_em_conflito,
    ordem_alterada_concorrente,
    solicitante_nao_encontrado
)
from src.middlewares.observability_middleware import (
    ObservabilityMiddleware
)
from src.observability.metrics import http_metrics

app = FastAPI(
    title="API de Ordens de Serviço",
    version="1.0.0"
)
app.add_middleware(ObservabilityMiddleware)
app.add_exception_handler(NotFoundException, solicitante_nao_encontrado)
app.add_exception_handler(
    ConcurrentUpdateException,
    ordem_alterada_concorrente
)
app.add_exception_handler(
    IdempotencyConflictException,
    chave_idempotente_em_conflito
)
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.get("/db-check")
def db_check():
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return {"database": "connected", "result": result.scalar()}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(
        content=http_metrics.render(),
        media_type="text/plain; version=0.0.4"
    )