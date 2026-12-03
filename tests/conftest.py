import time
from collections.abc import Callable, Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app_template.api.deps import get_item_repository
from app_template.core.auth import TokenValidator, get_token_validator
from app_template.core.config import Settings
from app_template.main import create_app
from app_template.repositories.item_repository import InMemoryItemRepository


class ValidadorDeTeste(TokenValidator):
    """Valida tokens assinados com uma chave local, sem acessar o Entra ID."""

    def __init__(self, settings: Settings, chave_publica: Any) -> None:
        super().__init__(settings)
        self._chave_publica = chave_publica

    def _signing_key(self, token: str) -> Any:
        return self._chave_publica


@pytest.fixture(scope="session")
def chave_privada() -> Any:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        entra_tenant_id="tenant-teste",
        entra_audience="api://app-teste",
        environment="test",
    )


@pytest.fixture
def gerar_token(chave_privada: Any, settings: Settings) -> Callable[..., str]:
    def _gerar(
        roles: list[str] | None = None,
        *,
        audience: str | None = None,
        expira_em: int = 3600,
    ) -> str:
        agora = int(time.time())
        payload = {
            "iss": settings.entra_issuer,
            "aud": audience or settings.entra_audience,
            "iat": agora,
            "exp": agora + expira_em,
            "oid": "usuario-123",
            "name": "Usuario Teste",
            "roles": roles or [],
        }
        return jwt.encode(payload, chave_privada, algorithm="RS256")

    return _gerar


@pytest.fixture
def client(chave_privada: Any, settings: Settings) -> Iterator[TestClient]:
    app = create_app()
    repositorio = InMemoryItemRepository()
    validador = ValidadorDeTeste(settings, chave_privada.public_key())
    app.dependency_overrides[get_item_repository] = lambda: repositorio
    app.dependency_overrides[get_token_validator] = lambda: validador
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth() -> Callable[[str], dict[str, str]]:
    def _headers(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    return _headers
