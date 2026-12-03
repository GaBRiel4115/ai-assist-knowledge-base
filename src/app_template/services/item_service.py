"""Regras de negócio do recurso de exemplo (a cobertura de 70% é medida aqui, COD-004)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import structlog

from app_template.core.errors import AppError
from app_template.repositories.item_repository import ItemRepository
from app_template.schemas.item import ItemCreate, ItemRead, PaginaItens

logger = structlog.get_logger()


class ItemService:
    def __init__(self, repository: ItemRepository) -> None:
        self._repository = repository

    def criar(self, dados: ItemCreate, usuario_id: str) -> ItemRead:
        item = ItemRead(
            id=uuid4(),
            criado_em=datetime.now(UTC),
            criado_por=usuario_id,
            nome=dados.nome,
            descricao=dados.descricao,
        )
        self._repository.add(item)
        logger.info("item_criado", item_id=str(item.id))
        return item

    def obter(self, item_id: UUID) -> ItemRead:
        item = self._repository.get(item_id)
        if item is None:
            raise AppError("RECURSO_NAO_ENCONTRADO", "Item não encontrado.", 404)
        return item

    def listar(self, page: int, page_size: int) -> PaginaItens:
        itens, total = self._repository.list((page - 1) * page_size, page_size)
        return PaginaItens(items=itens, page=page, page_size=page_size, total=total)

    def esta_pronto(self) -> bool:
        return self._repository.ping()
