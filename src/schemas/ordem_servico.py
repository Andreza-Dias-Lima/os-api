from pydantic import BaseModel
from pydantic import Field
from pydantic import ConfigDict


class CriarOrdemServicoRequest(BaseModel):

    solicitante_id: str

    descricao: str = Field(
        min_length=3,
        max_length=500
    )

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


class AtualizarOrdemServicoRequest(BaseModel):

    descricao: str = Field(
        min_length=3,
        max_length=500
    )

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid"
    )


class OrdemServicoResponse(BaseModel):

    id: str
    solicitante_id: str
    descricao: str
    status: str

    model_config = ConfigDict(
        from_attributes=True
    )