from http import HTTPStatus

from fastapi import Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.exceptions.concurrent_update import ConcurrentUpdateException
from src.exceptions.idempotency_conflict import IdempotencyConflictException
from src.exceptions.not_found import NotFoundException
from src.exceptions.order_not_found import OrdemServicoNaoEncontrada


def create_problem_response(
    status_code: int,
    problem_type: str,
    title: str,
    detail: str,
    instance: str,
    headers: dict[str, str] | None = None,
    extensions: dict[str, object] | None = None
) -> JSONResponse:
    body: dict[str, object] = {
        "type": problem_type,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance
    }
    if extensions:
        body.update(extensions)
    return JSONResponse(
        status_code=status_code,
        content=body,
        headers=headers,
        media_type="application/problem+json"
    )


async def http_exception(
    request: Request,
    exc: StarletteHTTPException
) -> JSONResponse:
    titles = {
        status.HTTP_401_UNAUTHORIZED: "Não autenticado",
        status.HTTP_403_FORBIDDEN: "Acesso negado",
        status.HTTP_404_NOT_FOUND: "Recurso não encontrado",
        status.HTTP_405_METHOD_NOT_ALLOWED: "Método não permitido"
    }
    title = titles.get(exc.status_code)
    if title is None:
        try:
            title = HTTPStatus(exc.status_code).phrase
        except ValueError:
            title = f"HTTP {exc.status_code}"
    detail = (
        exc.detail
        if isinstance(exc.detail, str)
        else "A solicitação não pôde ser processada."
    )
    return create_problem_response(
        status_code=exc.status_code,
        problem_type=f"urn:os-api:problem:http-{exc.status_code}",
        title=title,
        detail=detail,
        instance=request.url.path,
        headers=exc.headers
    )


async def validation_error(
    request: Request,
    exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {
            "location": list(error["loc"]),
            "message": error["msg"],
            "code": error["type"]
        }
        for error in exc.errors()
    ]
    return create_problem_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        problem_type="urn:os-api:problem:validation",
        title="Requisição inválida",
        detail="Um ou mais campos enviados são inválidos.",
        instance=request.url.path,
        extensions={"errors": errors}
    )


async def solicitante_nao_encontrado(
    request: Request,
    exc: NotFoundException
) -> JSONResponse:
    return create_problem_response(
        status_code=exc.status,
        problem_type="urn:os-api:problem:requester-not-found",
        title=exc.title,
        detail=exc.detail,
        instance=request.url.path
    )


async def ordem_servico_nao_encontrada(
    request: Request,
    exc: OrdemServicoNaoEncontrada
) -> JSONResponse:
    return create_problem_response(
        status_code=status.HTTP_404_NOT_FOUND,
        problem_type="urn:os-api:problem:order-not-found",
        title="Ordem de serviço não encontrada",
        detail="A ordem de serviço não existe.",
        instance=request.url.path
    )


async def ordem_alterada_concorrente(
    request: Request,
    exc: ConcurrentUpdateException
) -> JSONResponse:
    return create_problem_response(
        status_code=status.HTTP_409_CONFLICT,
        problem_type="urn:os-api:problem:concurrent-update",
        title="Conflito de versão",
        detail="A ordem mudou. Consulte a versão atual e tente novamente.",
        instance=request.url.path
    )


async def chave_idempotente_em_conflito(
    request: Request,
    exc: IdempotencyConflictException
) -> JSONResponse:
    return create_problem_response(
        status_code=status.HTTP_409_CONFLICT,
        problem_type="urn:os-api:problem:idempotency-conflict",
        title="Conflito de idempotência",
        detail="A Idempotency-Key já foi usada com dados diferentes.",
        instance=request.url.path
    )
