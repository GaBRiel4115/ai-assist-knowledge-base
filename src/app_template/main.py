"""Ponto de entrada. Execução: uvicorn app_template.main:create_app --factory"""

from fastapi import FastAPI

from app_template.api import health, itens
from app_template.core.config import get_settings
from app_template.core.correlation import CorrelationIdMiddleware
from app_template.core.errors import register_exception_handlers
from app_template.core.logging import configure_logging
from app_template.core.telemetry import configure_telemetry


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings)
    configure_telemetry(settings)

    app = FastAPI(
        title=settings.service_name,
        version="0.1.0",
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.add_middleware(CorrelationIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(itens.router)
    return app
