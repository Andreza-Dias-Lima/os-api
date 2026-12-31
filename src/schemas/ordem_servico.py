from typing import Annotated

from pydantic import BaseModel
from pydantic import Field
from pydantic import ConfigDict


DescricaoOrdemServico = Annotated[
    str,
    Field(min_length=3, max_length=500)
]


class CriarOrdemServicoRequest(BaseModel):

    solicitante_id: str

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