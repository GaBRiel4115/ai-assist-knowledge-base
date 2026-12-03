"""Configuração da aplicação via variáveis de ambiente (COD-002)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env.local", extra="ignore")

    service_name: str = "app-template"
    environment: str = "dev"
    log_level: str = "INFO"

    # Entra ID (SEC-001). O audience costuma ser o client id ou api://<client id>.
    entra_tenant_id: str = ""
    entra_audience: str = ""

    # Application Insights (COD-003). Vazio desliga a exportação.
    applicationinsights_connection_string: str = ""

    @property
    def entra_issuer(self) -> str:
        return f"https://login.microsoftonline.com/{self.entra_tenant_id}/v2.0"

    @property
    def entra_jwks_url(self) -> str:
        return f"https://login.microsoftonline.com/{self.entra_tenant_id}/discovery/v2.0/keys"


@lru_cache
def get_settings() -> Settings:
    return Settings()
