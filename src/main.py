from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.dependencies import get_database_health_check
from src.api.ordem_servico import router
from src.database.contracts import DatabaseHealthCheck
from src.database.session import engine
from src.exceptions.concurrent_update import (
    ConcurrentUpdateException
)
from src.exceptions.idempotency_conflict import (
    IdempotencyConflictException
)
from src.exceptions.not_found import (
    NotFoundException
)
from src.exceptions.order_not_found import OrdemServicoNaoEncontrada
from src.middlewares.exception_handler import (
    chave_idempotente_em_conflito,
    http_exception,
    ordem_servico_nao_encontrada,
    ordem_alterada_concorrente,
    solicitante_nao_encontrado,
    validation_error
)
from src.middlewares.observability_middleware import (
    ObservabilityMiddleware
)
from src.observability.metrics import render_metrics
from src.observability.tracing import (
    configure_tracing,
    instrument_sqlalchemy
)

tracer_provider = configure_tracing("os-api")
instrument_sqlalchemy(engine)
app = FastAPI(
    title="API de Ordens de Serviço",
    version="1.0.0"
)
app.add_middleware(ObservabilityMiddleware)
app.add_exception_handler(NotFoundException, solicitante_nao_encontrado)
app.add_exception_handler(
    OrdemServicoNaoEncontrada,
    ordem_servico_nao_encontrada
)
app.add_exception_handler(StarletteHTTPException, http_exception)
app.add_exception_handler(RequestValidationError, validation_error)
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
    content, content_type = render_metrics()
    return Response(
        content=content,
        media_type=content_type
    )


FastAPIInstrumentor.instrument_app(
    app,
    tracer_provider=tracer_provider,
    excluded_urls="/metrics"
)