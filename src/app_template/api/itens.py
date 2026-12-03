"""Rotas do recurso de exemplo: /api/v1/itens (ARC-003)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from app_template.api.deps import ItemServiceDep
from app_template.core.auth import EDITOR, LEITOR, User, require_role
from app_template.schemas.item import ItemCreate, ItemRead, PaginaItens

router = APIRouter(prefix="/api/v1/itens", tags=["itens"])


@router.get("", response_model=PaginaItens)
def listar_itens(
    service: ItemServiceDep,
    _usuario: Annotated[User, require_role(*LEITOR)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginaItens:
    return service.listar(page, page_size)


@router.post("", response_model=ItemRead, status_code=201)
def criar_item(
    dados: ItemCreate,
    service: ItemServiceDep,
    usuario: Annotated[User, require_role(*EDITOR)],
) -> ItemRead:
    return service.criar(dados, usuario.id)


@router.get("/{item_id}", response_model=ItemRead)
def obter_item(
    item_id: UUID,
    service: ItemServiceDep,
    _usuario: Annotated[User, require_role(*LEITOR)],
) -> ItemRead:
    return service.obter(item_id)
