from uuid import uuid4

import pytest

from app_template.core.errors import AppError
from app_template.repositories.item_repository import InMemoryItemRepository
from app_template.schemas.item import ItemCreate
from app_template.services.item_service import ItemService


@pytest.fixture
def service() -> ItemService:
    return ItemService(InMemoryItemRepository())


def test_cria_item_registrando_o_usuario(service: ItemService) -> None:
    item = service.criar(ItemCreate(nome="Notebook"), "usuario-1")

    assert item.nome == "Notebook"
    assert item.criado_por == "usuario-1"


def test_retorna_item_existente(service: ItemService) -> None:
    criado = service.criar(ItemCreate(nome="Monitor"), "usuario-1")

    assert service.obter(criado.id) == criado


def test_lanca_erro_404_quando_item_nao_existe(service: ItemService) -> None:
    with pytest.raises(AppError) as erro:
        service.obter(uuid4())

    assert erro.value.status_code == 404
    assert erro.value.code == "RECURSO_NAO_ENCONTRADO"


def test_lista_itens_com_paginacao(service: ItemService) -> None:
    for numero in range(5):
        service.criar(ItemCreate(nome=f"Item {numero}"), "usuario-1")

    pagina = service.listar(page=2, page_size=2)

    assert pagina.total == 5
    assert len(pagina.items) == 2
    assert pagina.page == 2


def test_informa_que_esta_pronto_quando_repositorio_responde(service: ItemService) -> None:
    assert service.esta_pronto() is True
