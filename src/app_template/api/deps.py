"""Injeção de dependências da camada de API."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app_template.repositories.item_repository import InMemoryItemRepository, ItemRepository
from app_template.services.item_service import ItemService


@lru_cache
def get_item_repository() -> ItemRepository:
    return InMemoryItemRepository()


def get_item_service(
    repository: Annotated[ItemRepository, Depends(get_item_repository)],
) -> ItemService:
    return ItemService(repository)


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
