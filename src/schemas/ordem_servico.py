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

    version: int = Field(gt=0)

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
    version: int

    model_config = ConfigDict(
        from_attributes=True
    )