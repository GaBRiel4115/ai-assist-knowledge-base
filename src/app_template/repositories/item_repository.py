"""Acesso a dados do recurso de exemplo.

ATENÇÃO: a implementação em memória serve só para o template rodar e ser testado.
Aplicações que guardam informações devem trocá-la por uma implementação com SQLAlchemy
em Azure SQL ou PostgreSQL gerenciado (ARC-002), mantendo a mesma interface.
"""

from typing import Protocol
from uuid import UUID

from app_template.schemas.item import ItemRead


class ItemRepository(Protocol):
    def add(self, item: ItemRead) -> ItemRead: ...

    def get(self, item_id: UUID) -> ItemRead | None: ...

    def list(self, offset: int, limit: int) -> tuple[list[ItemRead], int]: ...

    def ping(self) -> bool: ...


class InMemoryItemRepository:
    def __init__(self) -> None:
        self._items: dict[UUID, ItemRead] = {}

    def add(self, item: ItemRead) -> ItemRead:
        self._items[item.id] = item
        return item

    def get(self, item_id: UUID) -> ItemRead | None:
        return self._items.get(item_id)

    def list(self, offset: int, limit: int) -> tuple[list[ItemRead], int]:
        todos = sorted(self._items.values(), key=lambda i: i.criado_em)
        return todos[offset : offset + limit], len(todos)

    def ping(self) -> bool:
        return True
