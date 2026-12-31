from fastapi import APIRouter, Depends, Header, HTTPException, Response, status

from src.api.dependencies import get_ordem_servico_service
from src.core.auth import get_current_solicitante
from src.exceptions.concurrent_update import ConcurrentUpdateException

from src.schemas.ordem_servico import (
    AtualizarOrdemServicoRequest,
    CriarOrdemServicoRequest,
    OrdemServicoResponse
)

from src.services.ordem_servico_service import (
    OrdemServicoService
)

from src.exceptions.idempotency_conflict import IdempotencyConflictException

router = APIRouter(
    prefix="/ordens-servico",
    tags=["Ordens de Serviço"]
)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=OrdemServicoResponse
)
def criar_ordem_servico(
    request: CriarOrdemServicoRequest,
    idempotency_key: str = Header(..., min_length=1, max_length=255),
    solicitante_autenticado: str = Depends(get_current_solicitante),
    service: OrdemServicoService = Depends(get_ordem_servico_service)
):
    if request.solicitante_id != solicitante_autenticado:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Não é permitido criar OS para outro solicitante"
        )

    try:
        return service.criar(
            solicitante_id=solicitante_autenticado,
            descricao=request.descricao,
            idempotency_key=idempotency_key
        )
    except IdempotencyConflictException:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key já utilizada por outro solicitante"
        ) from None


@router.get("", response_model=list[OrdemServicoResponse])
def listar_ordens_servico(
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoService = Depends(get_ordem_servico_service)
):
    return service.listar(solicitante_id)


@router.get("/{ordem_id}", response_model=OrdemServicoResponse)
def buscar_ordem_servico(
    ordem_id: str,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoService = Depends(get_ordem_servico_service)
):
    ordem = service.buscar(ordem_id, solicitante_id)
    if ordem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return ordem


@router.put("/{ordem_id}", response_model=OrdemServicoResponse)
def atualizar_ordem_servico(
    ordem_id: str,
    request: AtualizarOrdemServicoRequest,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoService = Depends(get_ordem_servico_service)
):
    try:
        ordem = service.atualizar(
            ordem_id,
            solicitante_id,
            request.version,
            request.descricao
        )
    except ConcurrentUpdateException:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A ordem foi alterada por outra requisição; consulte-a e tente novamente"
        ) from None
    if ordem is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return ordem


@router.delete("/{ordem_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_ordem_servico(
    ordem_id: str,
    solicitante_id: str = Depends(get_current_solicitante),
    service: OrdemServicoService = Depends(get_ordem_servico_service)
):
    try:
        excluida = service.excluir(ordem_id, solicitante_id)
    except ConcurrentUpdateException:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A ordem foi alterada por outra requisição; consulte-a e tente novamente"
        ) from None
    if not excluida:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ordem de serviço não encontrada"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)