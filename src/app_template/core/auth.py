"""Autenticação via Entra ID e autorização por papéis (SEC-001)."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from app_template.core.config import Settings, get_settings
from app_template.core.errors import AppError

# Papéis (app roles do Entra ID). Cada papel inclui os de nível mais alto.
LEITOR = ("Leitor", "Editor", "Administrador")
EDITOR = ("Editor", "Administrador")
ADMINISTRADOR = ("Administrador",)


@dataclass(frozen=True)
class User:
    id: str
    name: str
    roles: frozenset[str]


class TokenValidator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._jwks_client = PyJWKClient(settings.entra_jwks_url, cache_keys=True)

    def _signing_key(self, token: str) -> Any:
        return self._jwks_client.get_signing_key_from_jwt(token).key

    def validate(self, token: str) -> User:
        """Valida assinatura, emissor, audiência e expiração. Nunca desabilitar."""
        try:
            claims = jwt.decode(
                token,
                self._signing_key(token),
                algorithms=["RS256"],
                audience=self._settings.entra_audience,
                issuer=self._settings.entra_issuer,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise AppError("TOKEN_INVALIDO", "Token inválido ou expirado.", 401) from exc

        return User(
            id=str(claims.get("oid") or claims.get("sub") or ""),
            name=str(claims.get("name") or ""),
            roles=frozenset(str(r) for r in claims.get("roles", [])),
        )


@lru_cache
def get_token_validator() -> TokenValidator:
    return TokenValidator(get_settings())


_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    validator: Annotated[TokenValidator, Depends(get_token_validator)],
) -> User:
    if credentials is None:
        raise AppError("NAO_AUTENTICADO", "Token de acesso ausente.", 401)
    return validator.validate(credentials.credentials)


def require_role(*papeis: str) -> Any:
    """Dependência que exige um dos papéis informados (menor privilégio)."""

    def verificar(user: Annotated[User, Depends(get_current_user)]) -> User:
        if not user.roles.intersection(papeis):
            raise AppError("ACESSO_NEGADO", "Papel insuficiente para esta operação.", 403)
        return user

    return Depends(verificar)
