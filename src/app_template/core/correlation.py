"""Propaga o x-correlation-id e registra cada requisição (COD-003)."""

import re
import uuid

import structlog
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

CORRELATION_HEADER = "x-correlation-id"
_VALIDO = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

logger = structlog.get_logger()


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        recebido = request.headers.get(CORRELATION_HEADER, "")
        correlation_id = recebido if _VALIDO.match(recebido) else str(uuid.uuid4())
        request.state.correlation_id = correlation_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)

        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = correlation_id
        logger.info(
            "requisicao_concluida",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
        )
        return response
