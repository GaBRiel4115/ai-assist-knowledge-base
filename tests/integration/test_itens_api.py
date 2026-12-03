from collections.abc import Callable
from uuid import uuid4

from fastapi.testclient import TestClient

URL = "/api/v1/itens"


def test_cria_item_com_papel_editor(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    resposta = client.post(
        URL, json={"nome": "Notebook"}, headers=auth(gerar_token(["Editor"]))
    )

    assert resposta.status_code == 201
    assert resposta.json()["criado_por"] == "usuario-123"


def test_retorna_422_quando_nome_do_item_e_vazio(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    resposta = client.post(URL, json={"nome": ""}, headers=auth(gerar_token(["Editor"])))

    assert resposta.status_code == 422
    assert resposta.json()["error"]["code"] == "ENTRADA_INVALIDA"


def test_retorna_401_quando_token_esta_ausente(client: TestClient) -> None:
    resposta = client.get(URL)

    assert resposta.status_code == 401
    erro = resposta.json()["error"]
    assert erro["code"] == "NAO_AUTENTICADO"
    assert erro["correlation_id"]


def test_retorna_401_quando_token_esta_expirado(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    token = gerar_token(["Leitor"], expira_em=-60)

    resposta = client.get(URL, headers=auth(token))

    assert resposta.status_code == 401
    assert resposta.json()["error"]["code"] == "TOKEN_INVALIDO"


def test_retorna_401_quando_audiencia_do_token_esta_incorreta(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    token = gerar_token(["Leitor"], audience="api://outra-aplicacao")

    resposta = client.get(URL, headers=auth(token))

    assert resposta.status_code == 401


def test_retorna_403_quando_leitor_tenta_criar_item(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    resposta = client.post(URL, json={"nome": "X"}, headers=auth(gerar_token(["Leitor"])))

    assert resposta.status_code == 403
    assert resposta.json()["error"]["code"] == "ACESSO_NEGADO"


def test_lista_itens_com_paginacao(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    editor = auth(gerar_token(["Editor"]))
    for numero in range(3):
        client.post(URL, json={"nome": f"Item {numero}"}, headers=editor)

    resposta = client.get(URL, params={"page": 1, "page_size": 2}, headers=editor)

    corpo = resposta.json()
    assert resposta.status_code == 200
    assert corpo["total"] == 3
    assert len(corpo["items"]) == 2


def test_retorna_422_quando_page_size_excede_o_maximo(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    resposta = client.get(
        URL, params={"page_size": 101}, headers=auth(gerar_token(["Leitor"]))
    )

    assert resposta.status_code == 422


def test_retorna_404_quando_item_nao_existe(
    client: TestClient, gerar_token: Callable[..., str], auth: Callable[[str], dict[str, str]]
) -> None:
    resposta = client.get(f"{URL}/{uuid4()}", headers=auth(gerar_token(["Leitor"])))

    assert resposta.status_code == 404
    assert resposta.json()["error"]["code"] == "RECURSO_NAO_ENCONTRADO"


def test_propaga_o_correlation_id_recebido(client: TestClient) -> None:
    resposta = client.get("/health/live", headers={"x-correlation-id": "abc-123"})

    assert resposta.headers["x-correlation-id"] == "abc-123"


def test_health_live_responde_sem_autenticacao(client: TestClient) -> None:
    assert client.get("/health/live").status_code == 200


def test_health_ready_responde_sem_autenticacao(client: TestClient) -> None:
    assert client.get("/health/ready").status_code == 200


def test_publica_a_especificacao_openapi(client: TestClient) -> None:
    resposta = client.get("/api/v1/openapi.json")

    assert resposta.status_code == 200
    assert "/api/v1/itens" in resposta.json()["paths"]
