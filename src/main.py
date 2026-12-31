from fastapi import FastAPI
from fastapi.responses import Response

from sqlalchemy import text

from src.database.base import Base
from src.database.session import engine

from src.models.ordem_servico import OrdemServico
from src.api.ordem_servico import router

from src.middlewares.exception_handler import (
    requester_not_found_handler
)

from src.exceptions.not_found import (
    NotFoundException
)

from src.middlewares.observability_middleware import (
    ObservabilityMiddleware
)
from src.observability.metrics import http_metrics

app = FastAPI(
    title="API Ordem de Serviço",
    version="1.0.0"
)

app.add_middleware(
    ObservabilityMiddleware
)

app.add_exception_handler(
    NotFoundException,
    requester_not_found_handler
)

app.include_router(
    router
)


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.get("/db-check")
def db_check():

    with engine.connect() as conn:

        result = conn.execute(
            text("SELECT 1")
        )

        return {
            "database": "connected",
            "result": result.scalar()
        }


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(
        content=http_metrics.render(),
        media_type="text/plain; version=0.0.4"
    )