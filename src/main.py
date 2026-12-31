from fastapi import Depends, FastAPI
from fastapi.responses import Response

from src.api.dependencies import get_database_health_check
from src.api.ordem_servico import router
from src.database.contracts import DatabaseHealthCheck
from src.exceptions.concurrent_update import (
    ConcurrentUpdateException
)
from src.exceptions.idempotency_conflict import (
    IdempotencyConflictException
)
from src.exceptions.not_found import (
    NotFoundException
)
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
def db_check(
    health_check: DatabaseHealthCheck = Depends(get_database_health_check)
):
    return {
        "database": "connected",
        "result": health_check.check()
    }


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(
        content=http_metrics.render(),
        media_type="text/plain; version=0.0.4"
    )