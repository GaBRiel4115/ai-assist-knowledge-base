"""Erros no formato padrão com correlation_id (ARC-003)."""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = structlog.get_logger()

_CODIGOS_HTTP = {
    401: "NAO_AUTENTICADO",
    403: "ACESSO_NEGADO",
    404: "RECURSO_NAO_ENCONTRADO",
    405: "METODO_NAO_PERMITIDO",
}


class AppError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _resposta(request: Request, status_code: int, code: str, message: str) -> JSONResponse:
    corpo: dict[str, Any] = {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": getattr(request.state, "correlation_id", "-"),
        }
    }
    return JSONResponse(status_code=status_code, content=corpo)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return _resposta(request, exc.status_code, exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        codigo = _CODIGOS_HTTP.get(exc.status_code, "ERRO_HTTP")
        return _resposta(request, exc.status_code, codigo, "Requisição não atendida.")

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        logger.warning("entrada_invalida", erros=len(exc.errors()))
        return _resposta(request, 422, "ENTRADA_INVALIDA", "Dados de entrada inválidos.")

    @app.exception_handler(Exception)
    async def _erro_interno(request: Request, exc: Exception) -> JSONResponse:
        # O stack trace vai só para o log, nunca para a resposta (SEC-007).
        logger.exception("erro_nao_tratado")
        return _resposta(request, 500, "ERRO_INTERNO", "Erro interno. Informe o correlation_id.")
