from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.orm import Session

from src.core.auth import get_current_solicitante
from src.database.dependencies import get_db
from src.exceptions.concurrent_update import ConcurrentUpdateException

from src.repositories.ordem_servico_repository import (
    OrdemServicoRepository
)

from src.repositories.idempotency_repository import (
    IdempotencyRepository
)

from src.repositories.outbox_repository import (
    OutboxRepository
)

from src.schemas.ordem_servico import (
    AtualizarOrdemServicoRequest,
    CriarOrdemServicoRequest,
    OrdemServicoResponse
)

from src.services.ordem_servico_service import (
    OrdemServicoService
)

from src.integrations.fake_requester_client import FakeRequesterClient
from src.exceptions.idempotency_conflict import IdempotencyConflictException

router = APIRouter(
    prefix="/ordens-servico",
    tags=["Ordens de Serviço"]
)


def get_requester_client():
    return FakeRequesterClient()


def get_service(db: Session) -> OrdemServicoService:
    return OrdemServicoService(
        repository=OrdemServicoRepository(db),
        requester_client=get_requester_client(),
        idempotency_repository=IdempotencyRepository(db),
        outbox_repository=OutboxRepository(db)
    )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=OrdemServicoResponse
)
def criar_ordem_servico(
    request: CriarOrdemServicoRequest,
    db: Session = Depends(get_db),
    idempotency_key: str = Header(..., min_length=1, max_length=255),
    solicitante_autenticado: str = Depends(get_current_solicitante)
):
    if request.solicitante_id != solicitante_autenticado:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Não é permitido criar OS para outro solicitante"
        )

    service = get_service(db)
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
    db: Session = Depends(get_db),
    solicitante_id: str = Depends(get_current_solicitante)
):
    return get_service(db).listar(solicitante_id)


@router.get("/{ordem_id}", response_model=OrdemServicoResponse)
def buscar_ordem_servico(
    ordem_id: str,
    db: Session = Depends(get_db),
    solicitante_id: str = Depends(get_current_solicitante)
):
    ordem = get_service(db).buscar(ordem_id, solicitante_id)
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
    db: Session = Depends(get_db),
    solicitante_id: str = Depends(get_current_solicitante)
):
    try:
        ordem = get_service(db).atualizar(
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
    db: Session = Depends(get_db),
    solicitante_id: str = Depends(get_current_solicitante)
):
    try:
        excluida = get_service(db).excluir(ordem_id, solicitante_id)
    except StaleDataError:
        db.rollback()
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