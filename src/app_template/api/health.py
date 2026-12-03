"""Health checks sem autenticação (COD-003)."""

from fastapi import APIRouter

from app_template.api.deps import ItemServiceDep
from app_template.core.errors import AppError

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    """A aplicação está rodando? Não verifica dependências."""
    return {"status": "ok"}


@router.get("/ready")
def ready(service: ItemServiceDep) -> dict[str, str]:
    """A aplicação consegue atender? Verifica banco e dependências críticas."""
    if not service.esta_pronto():
        raise AppError("SERVICO_INDISPONIVEL", "Dependência indisponível.", 503)
    return {"status": "ok"}
