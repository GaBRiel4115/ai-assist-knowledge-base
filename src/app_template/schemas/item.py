"""Schemas do recurso de exemplo. Copie este arquivo para cada entidade nova."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ItemCreate(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    descricao: str | None = Field(default=None, max_length=500)


class ItemRead(ItemCreate):
    id: UUID
    criado_em: datetime
    criado_por: str


class PaginaItens(BaseModel):
    items: list[ItemRead]
    page: int
    page_size: int
    total: int
