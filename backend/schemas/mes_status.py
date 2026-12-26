from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict


class MesStatusUpdate(BaseModel):
    status: Literal["fechado", "em_analise"]


class MesStatusResponse(BaseModel):
    competencia: date
    status: Literal["fechado", "em_analise"]
    # False = mes sem cadastro; `status` e o padrao ('em_analise'), nao uma escolha do Admin.
    definido: bool = True
    atualizado_em: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
