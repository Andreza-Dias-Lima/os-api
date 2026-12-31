from typing import Annotated

from pydantic import BaseModel
from pydantic import Field
from pydantic import ConfigDict


DescricaoOrdemServico = Annotated[
    str,
    Field(min_length=3, max_length=500)
]


class CriarOrdemServicoRequest(BaseModel):
    descricao: DescricaoOrdemServico

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


class AtualizarOrdemServicoRequest(BaseModel):

    version: int = Field(gt=0)

    descricao: DescricaoOrdemServico

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


class OrdemServicoResponse(BaseModel):

    id: str
    solicitante_id: str
    descricao: str
    status: str
    version: int

    model_config = ConfigDict(
        from_attributes=True
    )


class OrdemServicoPageResponse(BaseModel):
    items: list[OrdemServicoResponse]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)