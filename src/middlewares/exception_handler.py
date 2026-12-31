from fastapi import Request, status
from fastapi.responses import JSONResponse

from src.exceptions.concurrent_update import ConcurrentUpdateException
from src.exceptions.idempotency_conflict import IdempotencyConflictException
from src.exceptions.not_found import (
    NotFoundException
)

async def solicitante_nao_encontrado(
    request: Request,
    exc: NotFoundException
):
    return JSONResponse(
        status_code=exc.status,
        content={
            "type": exc.type,
            "title": exc.title,
            "status": exc.status,
            "detail": exc.detail
        }
    )


async def ordem_alterada_concorrente(
    request: Request,
    exc: ConcurrentUpdateException
):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": (
                "A ordem mudou. Consulte a versão atual e tente novamente."
            )
        }
    )


async def chave_idempotente_em_conflito(
    request: Request,
    exc: IdempotencyConflictException
):
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": (
                "A chave Idempotency-Key já foi usada com dados diferentes."
            )
        }
    )