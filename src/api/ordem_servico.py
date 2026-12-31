from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status
)

from src.api.dependencies import get_ordem_servico_service
from src.core.auth import get_current_solicitante

from src.schemas.ordem_servico import (
    AtualizarOrdemServicoRequest,
    CriarOrdemServicoRequest,
    OrdemServicoPageResponse,
    OrdemServicoResponse
)
from src.schemas.problem_details import problem_response_documentation
from src.services.contracts import OrdemServicoUseCase

router = APIRouter(
    prefix="/ordens-servico",
    tags=["Ordens de Serviço"]
)

_PROBLEM_DESCRIPTIONS = {
    401: "JWT ausente ou inválido.",
    404: "O recurso solicitado não foi encontrado.",
    409: "A operação conflita com o estado atual do recurso.",
    422: "Os dados enviados são inválidos.",
    500: "Ocorreu um erro interno ao processar a solicitação."
}


def _problem_responses(*status_codes: int) -> dict[int, dict[str, object]]:
    return {
        code: problem_response_documentation(_PROBLEM_DESCRIPTIONS[code])
        for code in status_codes
    }


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=OrdemServicoResponse,
    summary="Criar ordem de serviço",
    description=(
        "O solicitante é obtido do JWT. Reutilize a mesma Idempotency-Key "
        "com o mesmo corpo para receber a resposta original; usar a chave "
        "com dados diferentes retorna 409."
    ),
    responses=_problem_responses(401, 404, 409, 422, 500)
)
def criar_ordem_servico(
    request: CriarOrdemServicoRequest,
    idempotency_key: str = Header(
        ...,
        min_length=1,
        max_length=255,
        description=(
            "Chave do retry lógico. A mesma chave e o mesmo corpo reproduzem "
            "a resposta original; a mesma chave com outro corpo retorna 409."
        )
    ),
    solicitante_autenticado: str = Depends(get_current_solicitante),
    service: OrdemServicoUseCase = Depends(get_ordem_servico_service)
):
    return service.criar(
        solicitante_id=solicitante_autenticado,
        descricao=request.descricao,
        idempotency_key=idempotency_key
    )


@router.get(
    "",
    response_model=OrdemServicoPageResponse,
    summary="Listar ordens de serviço",
    description="Lista somente as ordens do solicitante autenticado.",
    responses=_problem_responses(401, 422, 500)
)
def listar_ordens_servico(
    limit: int = Query(
        20,
        ge=1,
        le=100,
        description="Quantidade máxima de ordens na página."
    ),
    offset: int = Query(
        0,
        ge=0,
        description="Quantidade de ordens a ignorar."
    ),
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoUseCase = Depends(get_ordem_servico_service)
):
    items, total = service.listar(solicitante_id, limit, offset)
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset
    }


@router.get(
    "/{ordem_id}",
    response_model=OrdemServicoResponse,
    responses=_problem_responses(401, 404, 500)
)
def buscar_ordem_servico(
    ordem_id: str,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoUseCase = Depends(get_ordem_servico_service)
):
    ordem = service.buscar(ordem_id, solicitante_id)
    if ordem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return ordem


@router.put(
    "/{ordem_id}",
    response_model=OrdemServicoResponse,
    deprecated=True,
    description="Rota mantida temporariamente; prefira PATCH.",
    responses=_problem_responses(401, 404, 409, 422, 500)
)
@router.patch(
    "/{ordem_id}",
    response_model=OrdemServicoResponse,
    summary="Atualizar descrição da ordem",
    description=(
        "Atualiza parcialmente a descrição. Envie a versão lida; uma versão "
        "desatualizada resulta em 409."
    ),
    responses=_problem_responses(401, 404, 409, 422, 500)
)
def atualizar_ordem_servico(
    ordem_id: str,
    request: AtualizarOrdemServicoRequest,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoUseCase = Depends(get_ordem_servico_service)
):
    ordem = service.atualizar(
        ordem_id,
        solicitante_id,
        request.version,
        request.descricao
    )
    if ordem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return ordem


@router.delete(
    "/{ordem_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_problem_responses(401, 404, 500)
)
def excluir_ordem_servico(
    ordem_id: str,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoUseCase = Depends(get_ordem_servico_service)
):
    excluida = service.excluir(ordem_id, solicitante_id)
    if not excluida:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)